import datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import config
from database import get_db
from auth import get_current_user, require_admin
from models import (
    User,
    Notification,
    SMSDeliveryLog,
    MissionReminder,
    Mission,
    Application,
)
from notification_service import create_notification
from backup_service import activate_backup_for_vacancy

router = APIRouter(tags=["Notifications & SMS"])

try:
    IST = ZoneInfo("Asia/Kolkata")
except Exception:
    IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30), name="Asia/Kolkata")


# -------------------------------------------------------------
# USER IN-APP NOTIFICATIONS (TASK 9.1 - 9.3)
# -------------------------------------------------------------

@router.get("/api/notifications")
def list_my_notifications(
    limit: int = 40,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Notification)
        .filter(Notification.recipient_user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(min(100, max(1, limit)))
        .all()
    )
    return [
        {
            "id": n.id,
            "notification_type": n.notification_type,
            "title": n.title,
            "message": n.message,
            "related_mission_id": n.related_mission_id,
            "related_assignment_id": n.related_assignment_id,
            "action_url": n.action_url,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.get("/api/notifications/unread-count")
def get_unread_notification_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cnt = (
        db.query(Notification)
        .filter(
            Notification.recipient_user_id == current_user.id,
            Notification.is_read == False,  # noqa: E712
        )
        .count()
    )
    return {"unread_count": cnt}


@router.patch("/api/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = db.query(Notification).filter(Notification.id == notification_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    if notif.recipient_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only access your own notifications.")
    notif.is_read = True
    db.commit()
    return {"message": "Notification marked as read.", "id": notif.id, "is_read": True}


@router.post("/api/notifications/mark-all-read")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    updated = (
        db.query(Notification)
        .filter(
            Notification.recipient_user_id == current_user.id,
            Notification.is_read == False,  # noqa: E712
        )
        .update({"is_read": True})
    )
    db.commit()
    return {"message": "All notifications marked as read.", "updated_count": updated}


# -------------------------------------------------------------
# ADMIN SMS LOGS & REMINDER PROCESSOR (TASK 9.9, 9.10)
# -------------------------------------------------------------

@router.get("/api/admin/notifications-sms")
def get_admin_sms_dashboard(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    total_notifications = db.query(Notification).count()
    simulated_sms = db.query(SMSDeliveryLog).filter(SMSDeliveryLog.delivery_status == "simulated").count()
    provider_accepted_sms = db.query(SMSDeliveryLog).filter(
        SMSDeliveryLog.delivery_status.in_(["provider_accepted", "sent", "delivered"])
    ).count()
    failed_sms = db.query(SMSDeliveryLog).filter(SMSDeliveryLog.delivery_status == "failed").count()
    skipped_sms = db.query(SMSDeliveryLog).filter(SMSDeliveryLog.delivery_status == "skipped").count()

    recent_logs = (
        db.query(SMSDeliveryLog)
        .order_by(SMSDeliveryLog.created_at.desc())
        .limit(50)
        .all()
    )

    current_mode = "live" if (config.SMS_ENABLED and config.SMS_MODE == "live") else "demo"
    return {
        "sms_enabled": config.SMS_ENABLED,
        "sms_mode": current_mode,
        "sms_provider": config.SMS_PROVIDER,
        "total_notifications": total_notifications,
        "simulated_sms_count": simulated_sms,
        "provider_accepted_sms_count": provider_accepted_sms,
        "failed_sms_count": failed_sms,
        "skipped_sms_count": skipped_sms,
        "recent_logs": [
            {
                "id": log.id,
                "recipient_user_id": log.recipient_user_id,
                "event_type": log.event_type,
                "masked_phone": log.masked_phone,
                "message_body": log.message_body,
                "delivery_mode": log.delivery_mode,
                "provider": log.provider,
                "provider_message_id": log.provider_message_id,
                "delivery_status": log.delivery_status,
                "attempt_count": log.attempt_count,
                "error_description": log.error_description,
                "created_at": log.created_at,
            }
            for log in recent_logs
        ],
    }


def process_due_reminders(db: Session, hours_ahead_override: int = 24) -> dict:
    """
    Processes due mission reminders (24h before, 2h before, confirmation deadline)
    using Asia/Kolkata local time. Deduplicated via MissionReminder unique constraint.
    """
    now_ist = datetime.datetime.now(IST)
    missions = (
        db.query(Mission)
        .filter(Mission.status.in_(["published", "recruiting", "preparing", "ready"]))
        .all()
    )

    sent_count = 0
    for m in missions:
        try:
            m_date = datetime.date.fromisoformat(str(m.date).strip())
        except ValueError:
            continue

        start_str = m.start_time or "09:00"
        try:
            hh, mm = map(int, start_str.split(":"))
            m_start_dt = datetime.datetime(m_date.year, m_date.month, m_date.day, hh, mm, tzinfo=IST)
        except Exception:
            m_start_dt = datetime.datetime(m_date.year, m_date.month, m_date.day, 9, 0, tzinfo=IST)

        delta_hours = (m_start_dt - now_ist).total_seconds() / 3600.0
        due_types = []
        if 0 <= delta_hours <= hours_ahead_override:
            due_types.append("24h_before")
        if 0 <= delta_hours <= 2.5:
            due_types.append("2h_before")

        # Check confirmation deadline
        if m.confirmation_deadline:
            try:
                dl_date = datetime.date.fromisoformat(str(m.confirmation_deadline).strip())
                if 0 <= (dl_date - now_ist.date()).days <= 1:
                    due_types.append("confirmation_deadline")
            except ValueError:
                pass

        if not due_types:
            continue

        for role in m.roles:
            for app in role.applications:
                vol = app.volunteer
                if not vol or not vol.user_id:
                    continue

                for r_type in due_types:
                    if r_type == "confirmation_deadline" and app.status != "awaiting_confirmation":
                        continue
                    if r_type in ("24h_before", "2h_before") and app.status not in ("confirmed", "standby"):
                        continue

                    existing = (
                        db.query(MissionReminder)
                        .filter(
                            MissionReminder.mission_id == m.id,
                            MissionReminder.user_id == vol.user_id,
                            MissionReminder.reminder_type == r_type,
                        )
                        .first()
                    )
                    if existing:
                        continue

                    rem = MissionReminder(
                        mission_id=m.id,
                        user_id=vol.user_id,
                        reminder_type=r_type,
                        scheduled_for=m_start_dt.replace(tzinfo=None),
                        sent_at=datetime.datetime.utcnow(),
                        status="sent",
                    )
                    db.add(rem)
                    db.flush()

                    if r_type == "confirmation_deadline":
                        title = "Confirmation Deadline Reminder"
                        msg = f"Please confirm your assignment for '{m.title}' ({m.date}) before the deadline."
                    else:
                        title = f"Upcoming Mission Reminder ({r_type.replace('_', ' ')})"
                        msg = f"'{m.title}' is scheduled on {m.date} ({m.time_slot}) at {m.neighbourhood_name}. Review your preparation checklist!"

                    create_notification(
                        db=db,
                        recipient_user_id=vol.user_id,
                        notification_type="mission_reminder",
                        title=title,
                        message=msg,
                        related_mission_id=m.id,
                        related_assignment_id=app.id,
                        action_url="/volunteer/my-missions",
                        event_key=f"rem_{m.id}_{vol.user_id}_{r_type}",
                        send_sms=True,
                        sms_message=f"SevaPath: {msg}",
                    )
                    sent_count += 1

    db.commit()
    return {"processed_at_ist": now_ist.isoformat(), "reminders_sent": sent_count}


@router.post("/api/admin/confirmations/process-expired")
def process_expired_confirmations(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """
    Task 15.2: Checks missions whose confirmation_deadline has passed in Asia/Kolkata
    and triggers backup replacement for unconfirmed primary assignments.
    """
    today_ist = datetime.datetime.now(IST).date()
    missions = (
        db.query(Mission)
        .filter(Mission.status.in_(["published", "recruiting", "preparing"]))
        .all()
    )
    triggered = 0
    for m in missions:
        if not m.confirmation_deadline:
            continue
        try:
            dl = datetime.date.fromisoformat(str(m.confirmation_deadline).strip())
        except ValueError:
            continue
        if dl >= today_ist:
            continue

        for role in m.roles:
            for app in role.applications:
                if app.status == "awaiting_confirmation" and app.assignment_type == "primary":
                    app.status = "declined"
                    app.cancellation_reason = "Confirmation deadline missed"
                    activate_backup_for_vacancy(db, app, "missed_deadline")
                    triggered += 1

    db.commit()
    return {"processed_at_ist": datetime.datetime.now(IST).isoformat(), "expired_replaced": triggered}


@router.post("/api/admin/reminders/process")
def admin_process_reminders(
    hours_ahead: int = 24,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return process_due_reminders(db, hours_ahead_override=hours_ahead)
