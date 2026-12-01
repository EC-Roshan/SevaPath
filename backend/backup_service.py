import datetime
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from models import (
    Application,
    MissionRole,
    TeamMember,
    BackupActivationLog,
    VolunteerProfile,
)
from matching import calculate_match_score
from validators import check_volunteer_schedule_conflict
from notification_service import create_notification
from reliability_service import calculate_volunteer_reliability, apply_reliability_ranking


def activate_backup_for_vacancy(
    db: Session,
    vacated_application: Application,
    trigger_reason: str,
    manual_replacement_volunteer_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Task 8: Deterministic Backup Activation workflow.
    Primary Cancellation/Decline/Absence -> Vacancy Detected -> Backup Selected
    -> Replacement Offered -> Backup Accepts -> Primary Position Filled.
    Never auto-confirms a backup without their acceptance, and prevents duplicate
    offers for the same vacancy.
    """
    role: MissionRole = vacated_application.role
    mission = role.mission

    # Prevent duplicate active replacement offer for the same vacancy
    existing_open_offer = (
        db.query(BackupActivationLog)
        .filter(
            BackupActivationLog.vacated_application_id == vacated_application.id,
            BackupActivationLog.status == "offered",
        )
        .first()
    )
    if existing_open_offer and not manual_replacement_volunteer_id:
        return {
            "activated": True,
            "status": "offered",
            "log_id": existing_open_offer.id,
            "message": "A replacement offer is already pending for this vacancy.",
        }

    # Check if role is already at full confirmed/awaiting primary capacity
    active_primary_count = (
        db.query(Application)
        .filter(
            Application.mission_role_id == role.id,
            Application.assignment_type == "primary",
            Application.status.in_(["confirmed", "awaiting_confirmation", "selected_primary"]),
            Application.id != vacated_application.id,
        )
        .count()
    )
    if active_primary_count >= (role.people_needed or 1):
        return {
            "activated": False,
            "status": "not_needed",
            "message": "Role primary capacity is already satisfied.",
        }

    # Gather standby candidates for this role
    standby_apps = (
        db.query(Application)
        .filter(
            Application.mission_role_id == role.id,
            Application.status.in_(["standby", "selected_backup"]),
        )
        .all()
    )

    if manual_replacement_volunteer_id:
        standby_apps = [a for a in standby_apps if a.volunteer_id == manual_replacement_volunteer_id]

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

    eligible_candidates = []
    for app in standby_apps:
        v: VolunteerProfile = app.volunteer
        if not v or (v.user and not getattr(v.user, "is_active", True)):
            continue
        v_dict = {
            "name": v.name,
            "skills": v.skills or [],
            "interests": v.interests or [],
            "experience_level": v.experience_level,
            "availability": v.availability or {},
            "location_lat": v.location_lat,
            "location_lng": v.location_lng,
            "max_distance_km": v.max_distance_km,
            "willingness_to_learn": v.willingness_to_learn,
        }
        score_data = calculate_match_score(v_dict, m_dict, r_dict)
        if not score_data["is_eligible"]:
            continue
        conflict = check_volunteer_schedule_conflict(
            db, v.id, mission, target_role_id=role.id, exclude_application_id=app.id
        )
        if conflict:
            continue

        rel_info = calculate_volunteer_reliability(db, v.id)
        ranked_score = apply_reliability_ranking(score_data["total_score"], rel_info)
        exp_rank = {"experienced": 3, "some": 2, "beginner": 1}.get(v.experience_level or "beginner", 1)
        eligible_candidates.append({
            "app": app,
            "volunteer": v,
            "score": score_data["total_score"],
            "ranked_score": ranked_score,
            "distance_km": score_data["distance_km"],
            "exp_rank": exp_rank,
        })

    eligible_candidates.sort(key=lambda c: (c["ranked_score"], c["score"], c["exp_rank"], -c["volunteer"].id), reverse=True)

    if not eligible_candidates:
        log = BackupActivationLog(
            mission_id=mission.id,
            mission_role_id=role.id,
            vacated_volunteer_id=vacated_application.volunteer_id,
            vacated_application_id=vacated_application.id,
            trigger_reason=trigger_reason,
            selection_explanation="No eligible, conflict-free standby backup volunteers available.",
            status="unfilled",
        )
        db.add(log)
        db.flush()

        # Notify organisation of unfilled vacancy
        if mission.organisation and mission.organisation.user_id:
            create_notification(
                db=db,
                recipient_user_id=mission.organisation.user_id,
                notification_type="backup_unfilled",
                title="Unfilled Primary Vacancy",
                message=f"A primary position for '{role.role_name}' in '{mission.title}' is vacant ({trigger_reason}), and no eligible standby backup is available.",
                related_mission_id=mission.id,
                related_assignment_id=vacated_application.id,
                action_url="/org/backup",
                event_key=f"backup_unfilled_{vacated_application.id}_{log.id}",
            )
        return {
            "activated": False,
            "status": "unfilled",
            "log_id": log.id,
            "message": "No eligible standby backup available. Unfilled position alert sent to organisation.",
        }

    chosen = eligible_candidates[0]
    rep_app: Application = chosen["app"]
    rep_vol: VolunteerProfile = chosen["volunteer"]
    explanation = (
        f"Selected {rep_vol.name} (Match {chosen['score']}/100, {chosen['distance_km']}km away, "
        f"experience: {rep_vol.experience_level}) from standby roster for '{role.role_name}'."
    )

    rep_app.status = "replacement_offered"
    rep_app.match_score = chosen["score"]

    # Sync linked TeamMember if present
    tm = db.query(TeamMember).filter(TeamMember.application_id == rep_app.id).first()
    if tm:
        tm.confirmation_status = "replacement_offered"

    log = BackupActivationLog(
        mission_id=mission.id,
        mission_role_id=role.id,
        vacated_volunteer_id=vacated_application.volunteer_id,
        vacated_application_id=vacated_application.id,
        replacement_volunteer_id=rep_vol.id,
        replacement_application_id=rep_app.id,
        trigger_reason=trigger_reason,
        selection_explanation=explanation,
        status="offered",
    )
    db.add(log)
    db.flush()

    # Notify replacement volunteer (In-App + SMS)
    if rep_vol.user_id:
        create_notification(
            db=db,
            recipient_user_id=rep_vol.user_id,
            notification_type="backup_activation",
            title="Primary Position Replacement Offer",
            message=f"A primary '{role.role_name}' position opened in '{mission.title}' on {mission.date}. Accept in My Missions to fill this role.",
            related_mission_id=mission.id,
            related_assignment_id=rep_app.id,
            action_url="/volunteer/my-missions",
            event_key=f"backup_offer_{log.id}_{rep_app.id}",
            send_sms=True,
            sms_message=(
                f"SevaPath: A primary volunteer position is available for '{mission.title}' on {mission.date}. "
                "Please review and accept the replacement offer in your dashboard."
            ),
        )

    return {
        "activated": True,
        "status": "offered",
        "log_id": log.id,
        "replacement_volunteer_id": rep_vol.id,
        "replacement_volunteer_name": rep_vol.name,
        "explanation": explanation,
    }
