from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from models import Notification, User
from sms_service import dispatch_sms

IMPORTANT_SMS_EVENTS = {
    "verification_approved": ("confirmations", "SevaPath: Your organisation verification has been approved! You can now publish community missions."),
    "mission_invitation": ("invitations", None),
    "assignment_confirmation_required": ("confirmations", None),
    "mission_reminder": ("reminders", None),
    "mission_cancelled": ("cancellations", None),
    "mission_rescheduled": ("cancellations", None),
    "backup_activation": ("replacements", None),
    "replacement_accepted": ("replacements", None),
}


def create_notification(
    db: Session,
    recipient_user_id: int,
    notification_type: str,
    title: str,
    message: str,
    related_mission_id: Optional[int] = None,
    related_assignment_id: Optional[int] = None,
    action_url: Optional[str] = None,
    event_key: Optional[str] = None,
    send_sms: bool = False,
    sms_message: Optional[str] = None,
) -> Optional[Notification]:
    """
    Creates an idempotent in-app notification (deduplicated via event_key)
    and optionally dispatches an SMS for important events without failing the caller.
    """
    if event_key:
        existing = db.query(Notification).filter(Notification.event_key == event_key).first()
        if existing:
            return existing

    notif = Notification(
        recipient_user_id=recipient_user_id,
        notification_type=notification_type,
        title=title,
        message=message,
        related_mission_id=related_mission_id,
        related_assignment_id=related_assignment_id,
        action_url=action_url,
        event_key=event_key,
    )
    db.add(notif)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return None

    if send_sms or notification_type in IMPORTANT_SMS_EVENTS:
        user = db.query(User).filter(User.id == recipient_user_id).first()
        if user:
            raw_phone = None
            cc = "+91"
            consent = False
            prefs = None
            if user.role == "volunteer" and user.volunteer_profile:
                vp = user.volunteer_profile
                raw_phone = vp.phone_e164 or vp.contact
                cc = vp.country_code or "+91"
                consent = bool(vp.sms_consent)
                prefs = vp.sms_preferences
            elif user.role == "organisation" and user.organisation_profile:
                op = user.organisation_profile
                raw_phone = op.phone_e164 or op.contact
                cc = op.country_code or "+91"
                consent = bool(op.sms_consent)

            pref_key, default_tpl = IMPORTANT_SMS_EVENTS.get(notification_type, (None, None))
            body = sms_message or default_tpl or f"SevaPath: {title} - {message}"
            dispatch_sms(
                db=db,
                recipient_user=user,
                raw_phone=raw_phone,
                country_code=cc,
                sms_consent=consent,
                event_type=notification_type,
                message_body=body[:320],
                notification_id=notif.id,
                preference_key=pref_key,
                sms_preferences=prefs,
            )

    return notif
