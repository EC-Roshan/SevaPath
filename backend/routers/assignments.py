import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from auth import get_current_user
from models import (
    User,
    Mission,
    MissionRole,
    Application,
    MissionTeam,
    TeamMember,
    MentoringSession,
    BackupActivationLog,
    TrainingAssignment,
    VolunteerProfile,
)
import schemas
from matching import calculate_match_score
from validators import check_volunteer_schedule_conflict
from notification_service import create_notification
from readiness_service import compute_assignment_readiness
from backup_service import activate_backup_for_vacancy

router = APIRouter(tags=["Assignments & Backup Activation"])


def _get_vol_or_403(current_user: User):
    if current_user.role != "volunteer" or not current_user.volunteer_profile:
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    return current_user.volunteer_profile


def _get_org_mission_or_403(mission_id: int, current_user: User, db: Session) -> Mission:
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized to manage this mission.")
    return mission


# -------------------------------------------------------------
# FINALIZE TEAM & SEND ACTIONABLE ASSIGNMENTS (TASK 7.1)
# -------------------------------------------------------------

@router.post("/api/missions/{mission_id}/team/finalize")
def finalize_team_assignments(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = _get_org_mission_or_403(mission_id, current_user, db)
    if mission.status in ("cancelled", "completed"):
        raise HTTPException(status_code=400, detail=f"Cannot finalize team for a '{mission.status}' mission.")

    team = db.query(MissionTeam).filter(MissionTeam.mission_id == mission.id).first()
    if not team or not team.members:
        raise HTTPException(status_code=400, detail="Please save a proposed team before sending assignment invitations.")

    sent_count = 0
    for tm in team.members:
        app = (
            db.query(Application)
            .filter(
                Application.mission_role_id == tm.mission_role_id,
                Application.volunteer_id == tm.volunteer_id,
            )
            .first()
        )
        if not app:
            app = Application(
                mission_role_id=tm.mission_role_id,
                volunteer_id=tm.volunteer_id,
                match_score=tm.match_score,
                score_breakdown={},
            )
            db.add(app)
            db.flush()

        # Keep already confirmed volunteers confirmed unless reconfirmation is pending
        if app.status not in ("confirmed", "standby"):
            app.status = "awaiting_confirmation"
            tm.confirmation_status = "awaiting_confirmation"
        else:
            tm.confirmation_status = app.status

        app.assignment_type = tm.assignment_type
        app.is_team_leader = bool(tm.is_leader)
        app.mentor_volunteer_id = tm.mentor_volunteer_id
        tm.application_id = app.id
        compute_assignment_readiness(db, app)

        # Sync MentoringSession if mentor is paired
        if tm.mentor_volunteer_id and tm.assignment_type == "primary":
            existing_ms = (
                db.query(MentoringSession)
                .filter(
                    MentoringSession.mission_id == mission.id,
                    MentoringSession.beginner_volunteer_id == tm.volunteer_id,
                )
                .first()
            )
            if not existing_ms:
                db.add(MentoringSession(
                    mission_id=mission.id,
                    mission_role_id=tm.mission_role_id,
                    mentor_volunteer_id=tm.mentor_volunteer_id,
                    beginner_volunteer_id=tm.volunteer_id,
                    status="assigned",
                ))
            else:
                existing_ms.mentor_volunteer_id = tm.mentor_volunteer_id

        # Notify volunteer
        vol = tm.volunteer
        if vol and vol.user_id and app.status == "awaiting_confirmation":
            role_label = tm.role.role_name if tm.role else "Mission Role"
            create_notification(
                db=db,
                recipient_user_id=vol.user_id,
                notification_type="assignment_confirmation_required",
                title="Action Required: Confirm Mission Assignment",
                message=f"You have been assigned as {tm.assignment_type.upper()} for '{role_label}' in '{mission.title}' on {mission.date}. Please confirm or decline.",
                related_mission_id=mission.id,
                related_assignment_id=app.id,
                action_url="/volunteer/my-missions",
                event_key=f"assign_confirm_{mission.id}_{app.id}_{tm.assignment_type}",
                send_sms=True,
                sms_message=(
                    f"SevaPath: You have been assigned to '{mission.title}' on {mission.date}. "
                    "Please open your dashboard to confirm your participation."
                ),
            )
            sent_count += 1

    team.status = "finalized"
    db.commit()
    return {
        "message": f"Team finalized! Sent actionable confirmation requests to {sent_count} volunteer(s).",
        "sent_count": sent_count,
        "team_status": team.status,
    }


# -------------------------------------------------------------
# VOLUNTEER MY MISSIONS & ACTIONS (TASK 7.2, 7.3, 7.4, 7.5)
# -------------------------------------------------------------

@router.get("/api/volunteer/my-missions")
def get_volunteer_my_missions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol_or_403(current_user)
    apps = (
        db.query(Application)
        .filter(Application.volunteer_id == vol.id)
        .order_by(Application.updated_at.desc())
        .all()
    )

    items = []
    for a in apps:
        role = a.role
        mission = role.mission
        org = mission.organisation
        r_info = compute_assignment_readiness(db, a)

        # Mentor info
        mentor_name = a.mentor.name if a.mentor else None
        if not mentor_name:
            ms = (
                db.query(MentoringSession)
                .filter(
                    MentoringSession.mission_id == mission.id,
                    MentoringSession.beginner_volunteer_id == vol.id,
                )
                .first()
            )
            if ms and ms.mentor:
                mentor_name = ms.mentor.name

        # Team leader info
        leader_name = None
        if mission.team and mission.team.leader_volunteer_id:
            leader_v = db.query(VolunteerProfile).filter(VolunteerProfile.id == mission.team.leader_volunteer_id).first()
            leader_name = leader_v.name if leader_v else None

        # Required training modules for this volunteer & mission
        t_assigns = (
            db.query(TrainingAssignment)
            .filter(
                TrainingAssignment.volunteer_id == vol.id,
                TrainingAssignment.mission_id == mission.id,
            )
            .all()
        )
        trainings = [
            {
                "assignment_id": ta.id,
                "title": ta.module.title,
                "is_required": ta.module.is_required,
                "status": ta.progress.status if ta.progress else "not_started",
            }
            for ta in t_assigns
            if ta.module
        ]

        a_type = a.assignment_type or ("backup" if a.status in ("selected_backup", "standby") else "primary")
        items.append({
            "application_id": a.id,
            "mission_id": mission.id,
            "mission_title": mission.title,
            "cause": mission.cause,
            "org_name": org.org_name if org else "Community Organisation",
            "role_id": role.id,
            "role_name": role.role_name,
            "assignment_type": a_type,
            "is_team_leader": bool(a.is_team_leader),
            "team_leader_name": leader_name,
            "mission_date": mission.date,
            "start_time": mission.start_time,
            "end_time": mission.end_time,
            "time_slot": mission.time_slot,
            "location": f"{mission.neighbourhood_name}, {mission.city}",
            "mission_status": mission.status,
            "status": a.status,
            "needs_reconfirmation": bool(a.needs_reconfirmation or mission.needs_reconfirmation),
            "cancellation_reason": a.cancellation_reason,
            "mentor_name": mentor_name,
            "trainings": trainings,
            **r_info,
        })

    db.commit()
    return items


@router.post("/api/volunteer/assignments/{application_id}/accept")
def accept_volunteer_assignment(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol_or_403(current_user)
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    if app.volunteer_id != vol.id:
        raise HTTPException(status_code=403, detail="You cannot modify another volunteer's assignment.")

    role = app.role
    mission = role.mission

    # Idempotency check
    if app.status == "confirmed" and not app.needs_reconfirmation and not mission.needs_reconfirmation:
        return {"message": "Assignment is already confirmed.", "status": app.status}

    if app.status in ("cancelled", "declined", "not_selected"):
        raise HTTPException(status_code=400, detail=f"Cannot accept an assignment with status '{app.status}'.")

    # Task 7.4 Revalidation rules
    if not getattr(current_user, "is_active", True):
        raise HTTPException(status_code=403, detail="Your account is suspended.")
    if not mission.organisation or mission.organisation.verification_status != "verified":
        raise HTTPException(status_code=400, detail="Organisation is not verified.")
    if mission.status in ("cancelled", "completed"):
        raise HTTPException(status_code=400, detail=f"Mission is '{mission.status}' and cannot be confirmed.")

    v_dict = {
        "name": vol.name,
        "skills": vol.skills or [],
        "interests": vol.interests or [],
        "experience_level": vol.experience_level,
        "availability": vol.availability or {},
        "location_lat": vol.location_lat,
        "location_lng": vol.location_lng,
        "max_distance_km": vol.max_distance_km,
        "willingness_to_learn": vol.willingness_to_learn,
    }
    m_dict = {
        "date": mission.date,
        "time_slot": mission.time_slot,
        "start_time": mission.start_time,
        "end_time": mission.end_time,
        "cause": mission.cause,
        "location_lat": mission.location_lat,
        "location_lng": mission.location_lng,
    }
    r_dict = {
        "role_name": role.role_name,
        "required_skills": role.required_skills or [],
        "beginner_friendly": bool(role.beginner_friendly),
    }
    score_data = calculate_match_score(v_dict, m_dict, r_dict)
    if not score_data["is_eligible"]:
        raise HTTPException(
            status_code=400,
            detail=f"You are no longer eligible for this assignment: {score_data['ineligibility_reason']}.",
        )

    conflict = check_volunteer_schedule_conflict(
        db, vol.id, mission, target_role_id=role.id, exclude_application_id=app.id
    )
    if conflict:
        raise HTTPException(status_code=409, detail=conflict)

    is_replacement = app.status == "replacement_offered"
    is_backup = (app.assignment_type == "backup" or app.status == "selected_backup") and not is_replacement

    if not is_backup:
        # Enforce primary capacity before confirming primary or replacement
        confirmed_primary_cnt = (
            db.query(Application)
            .filter(
                Application.mission_role_id == role.id,
                Application.assignment_type == "primary",
                Application.status == "confirmed",
                Application.id != app.id,
            )
            .count()
        )
        if confirmed_primary_cnt >= (role.people_needed or 1):
            raise HTTPException(
                status_code=400,
                detail=f"Role '{role.role_name}' is already at full confirmed primary capacity ({role.people_needed}/{role.people_needed}).",
            )

    if is_replacement:
        app.assignment_type = "primary"
        app.status = "confirmed"
        app.confirmed_at = datetime.datetime.utcnow()
        app.needs_reconfirmation = False

        open_log = (
            db.query(BackupActivationLog)
            .filter(
                BackupActivationLog.replacement_application_id == app.id,
                BackupActivationLog.status == "offered",
            )
            .first()
        )
        if open_log:
            open_log.status = "accepted"
            open_log.resolved_at = datetime.datetime.utcnow()

        if mission.organisation and mission.organisation.user_id:
            create_notification(
                db=db,
                recipient_user_id=mission.organisation.user_id,
                notification_type="replacement_accepted",
                title="Backup Replacement Accepted",
                message=f"{vol.name} accepted the replacement offer for '{role.role_name}' in '{mission.title}'.",
                related_mission_id=mission.id,
                related_assignment_id=app.id,
                action_url="/org/backup",
                event_key=f"rep_accepted_{app.id}_{datetime.datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                send_sms=True,
                sms_message=f"SevaPath: {vol.name} accepted the primary replacement offer for '{mission.title}'.",
            )
    elif is_backup:
        app.assignment_type = "backup"
        app.status = "standby"
        app.confirmed_at = datetime.datetime.utcnow()
        app.needs_reconfirmation = False
    else:
        app.assignment_type = "primary"
        app.status = "confirmed"
        app.confirmed_at = datetime.datetime.utcnow()
        app.needs_reconfirmation = False

    tm = db.query(TeamMember).filter(TeamMember.application_id == app.id).first()
    if tm:
        tm.confirmation_status = app.status
        tm.assignment_type = app.assignment_type

    compute_assignment_readiness(db, app)

    if not is_replacement and mission.organisation and mission.organisation.user_id:
        create_notification(
            db=db,
            recipient_user_id=mission.organisation.user_id,
            notification_type="assignment_accepted",
            title="Volunteer Confirmed Participation",
            message=f"{vol.name} confirmed as {app.assignment_type} for '{role.role_name}' in '{mission.title}'.",
            related_mission_id=mission.id,
            related_assignment_id=app.id,
            event_key=f"assign_acc_{app.id}_{app.status}",
        )

    db.commit()
    return {
        "message": f"Participation confirmed ({app.status}).",
        "status": app.status,
        "assignment_type": app.assignment_type,
        "readiness_status": app.readiness_status,
    }


@router.post("/api/volunteer/assignments/{application_id}/decline")
def decline_volunteer_assignment(
    application_id: int,
    data: Optional[schemas.AssignmentActionSchema] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol_or_403(current_user)
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    if app.volunteer_id != vol.id:
        raise HTTPException(status_code=403, detail="You cannot modify another volunteer's assignment.")

    was_replacement = app.status == "replacement_offered"
    was_primary = (app.assignment_type == "primary" or app.status == "selected_primary") and not was_replacement

    app.status = "declined"
    app.cancellation_reason = data.reason if data else "Declined by volunteer"
    app.readiness_status = "pending"

    tm = db.query(TeamMember).filter(TeamMember.application_id == app.id).first()
    if tm:
        tm.confirmation_status = "declined"

    mission = app.role.mission
    backup_result = None

    if was_replacement:
        open_log = (
            db.query(BackupActivationLog)
            .filter(
                BackupActivationLog.replacement_application_id == app.id,
                BackupActivationLog.status == "offered",
            )
            .first()
        )
        if open_log:
            open_log.status = "declined"
            open_log.resolved_at = datetime.datetime.utcnow()
            if open_log.vacated_application_id:
                vacated_app = db.query(Application).filter(Application.id == open_log.vacated_application_id).first()
                if vacated_app:
                    backup_result = activate_backup_for_vacancy(db, vacated_app, "replacement_declined")
    elif was_primary:
        backup_result = activate_backup_for_vacancy(db, app, "declined")

    if mission.organisation and mission.organisation.user_id:
        create_notification(
            db=db,
            recipient_user_id=mission.organisation.user_id,
            notification_type="assignment_declined",
            title="Volunteer Declined Assignment",
            message=f"{vol.name} declined '{app.role.role_name}' in '{mission.title}'.",
            related_mission_id=mission.id,
            related_assignment_id=app.id,
            event_key=f"assign_dec_{app.id}",
        )

    db.commit()
    return {"message": "Assignment declined.", "status": "declined", "backup_activation": backup_result}


@router.post("/api/volunteer/assignments/{application_id}/cancel")
def cancel_volunteer_participation(
    application_id: int,
    data: Optional[schemas.AssignmentActionSchema] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol_or_403(current_user)
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    if app.volunteer_id != vol.id:
        raise HTTPException(status_code=403, detail="You cannot modify another volunteer's assignment.")
    if app.status in ("cancelled", "declined"):
        return {"message": f"Assignment is already '{app.status}'.", "status": app.status}

    was_primary = app.assignment_type == "primary" or app.status in ("confirmed", "selected_primary")
    app.status = "cancelled"
    app.cancellation_reason = (data.reason if data and data.reason else "Cancelled by volunteer")
    app.cancelled_at = datetime.datetime.utcnow()
    app.readiness_status = "pending"

    tm = db.query(TeamMember).filter(TeamMember.application_id == app.id).first()
    if tm:
        tm.confirmation_status = "cancelled"

    mission = app.role.mission
    if mission.organisation and mission.organisation.user_id:
        create_notification(
            db=db,
            recipient_user_id=mission.organisation.user_id,
            notification_type="volunteer_cancelled",
            title="Volunteer Cancelled Participation",
            message=f"{vol.name} cancelled '{app.role.role_name}' in '{mission.title}'. Reason: {app.cancellation_reason}",
            related_mission_id=mission.id,
            related_assignment_id=app.id,
            event_key=f"vol_cancel_{app.id}_{datetime.datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
        )

    backup_result = None
    if was_primary:
        backup_result = activate_backup_for_vacancy(db, app, "cancelled")

    db.commit()
    return {"message": "Participation cancelled.", "status": "cancelled", "backup_activation": backup_result}


@router.post("/api/volunteer/assignments/{application_id}/checklist")
def complete_preparation_checklist(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol_or_403(current_user)
    app = db.query(Application).filter(Application.id == application_id, Application.volunteer_id == vol.id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    app.checklist_completed = True
    r_info = compute_assignment_readiness(db, app)
    db.commit()
    return {"message": "Preparation checklist confirmed.", **r_info}


# -------------------------------------------------------------
# ORGANISATION BACKUP MANAGEMENT (TASK 8.4)
# -------------------------------------------------------------

@router.get("/api/missions/{mission_id}/backups")
def get_mission_backup_management(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = _get_org_mission_or_403(mission_id, current_user, db)

    primary_positions = []
    standby_volunteers = []
    vacancies = []
    pending_offers = []

    for role in mission.roles:
        confirmed_or_awaiting = [
            a for a in role.applications
            if (a.assignment_type == "primary" or a.status in ("selected_primary", "confirmed"))
            and a.status in ("confirmed", "awaiting_confirmation", "selected_primary")
        ]
        for a in confirmed_or_awaiting:
            primary_positions.append({
                "application_id": a.id,
                "role_id": role.id,
                "role_name": role.role_name,
                "volunteer_id": a.volunteer_id,
                "volunteer_name": a.volunteer.name if a.volunteer else "Volunteer",
                "status": a.status,
                "readiness_status": a.readiness_status,
            })

        standby_apps = [
            a for a in role.applications
            if a.status in ("standby", "selected_backup")
        ]
        for a in standby_apps:
            standby_volunteers.append({
                "application_id": a.id,
                "role_id": role.id,
                "role_name": role.role_name,
                "volunteer_id": a.volunteer_id,
                "volunteer_name": a.volunteer.name if a.volunteer else "Volunteer",
                "match_score": a.match_score,
                "status": a.status,
            })

        offer_apps = [a for a in role.applications if a.status == "replacement_offered"]
        for a in offer_apps:
            pending_offers.append({
                "application_id": a.id,
                "role_id": role.id,
                "role_name": role.role_name,
                "volunteer_id": a.volunteer_id,
                "volunteer_name": a.volunteer.name if a.volunteer else "Volunteer",
                "match_score": a.match_score,
            })

        # Vacated primary apps (declined / cancelled)
        vacated_apps = [
            a for a in role.applications
            if a.status in ("declined", "cancelled") and (a.assignment_type == "primary" or a.assignment_type is None)
        ]
        needed = max(1, role.people_needed or 1)
        unfilled = max(0, needed - len(confirmed_or_awaiting))
        if unfilled > 0:
            vacancies.append({
                "role_id": role.id,
                "role_name": role.role_name,
                "unfilled_count": unfilled,
                "vacated_applications": [
                    {
                        "application_id": va.id,
                        "volunteer_name": va.volunteer.name if va.volunteer else "Volunteer",
                        "status": va.status,
                        "reason": va.cancellation_reason,
                    }
                    for va in vacated_apps
                ],
            })

    logs = (
        db.query(BackupActivationLog)
        .filter(BackupActivationLog.mission_id == mission.id)
        .order_by(BackupActivationLog.created_at.desc())
        .all()
    )
    history = []
    for l in logs:
        vac_v = db.query(VolunteerProfile).filter(VolunteerProfile.id == l.vacated_volunteer_id).first() if l.vacated_volunteer_id else None
        rep_v = db.query(VolunteerProfile).filter(VolunteerProfile.id == l.replacement_volunteer_id).first() if l.replacement_volunteer_id else None
        role_obj = db.query(MissionRole).filter(MissionRole.id == l.mission_role_id).first()
        history.append({
            "id": l.id,
            "role_name": role_obj.role_name if role_obj else "",
            "vacated_volunteer_name": vac_v.name if vac_v else "N/A",
            "replacement_volunteer_name": rep_v.name if rep_v else "None available",
            "trigger_reason": l.trigger_reason,
            "selection_explanation": l.selection_explanation,
            "status": l.status,
            "created_at": l.created_at,
            "resolved_at": l.resolved_at,
        })

    return {
        "mission_id": mission.id,
        "primary_positions": primary_positions,
        "standby_volunteers": standby_volunteers,
        "vacancies": vacancies,
        "pending_offers": pending_offers,
        "history": history,
    }


@router.post("/api/missions/{mission_id}/backups/manual-offer")
def manual_backup_offer(
    mission_id: int,
    data: schemas.ManualBackupOfferSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = _get_org_mission_or_403(mission_id, current_user, db)
    vacated_app = db.query(Application).filter(Application.id == data.vacated_application_id).first()
    if not vacated_app or vacated_app.role.mission_id != mission.id:
        raise HTTPException(status_code=404, detail="Vacated assignment not found for this mission.")

    res = activate_backup_for_vacancy(
        db=db,
        vacated_application=vacated_app,
        trigger_reason="manual_override",
        manual_replacement_volunteer_id=data.replacement_volunteer_id,
    )
    if not res.get("activated"):
        raise HTTPException(status_code=400, detail=res.get("message", "Could not offer replacement."))
    db.commit()
    return res
