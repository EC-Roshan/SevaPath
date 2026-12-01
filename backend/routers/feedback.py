from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from database import get_db
from auth import get_current_user
from models import (
    User,
    Mission,
    MissionRole,
    Application,
    Attendance,
    TaskAssignment,
    MissionTask,
    VolunteerFeedback,
    OrganisationFeedback,
    VolunteerExperience,
    VolunteerProfile,
)
import schemas
from notification_service import create_notification
from growth_service import _record_skill_verification

router = APIRouter(tags=["Two-Way Feedback"])

MAX_FEEDBACK_CHARS = 1500


def _validate_rating(val: Optional[int], name: str, required: bool = True):
    if val is None:
        if required:
            raise HTTPException(status_code=400, detail=f"{name} is required (1-5).")
        return
    if not isinstance(val, int) or val < 1 or val > 5:
        raise HTTPException(status_code=400, detail=f"{name} must be an integer between 1 and 5.")


def _get_eligible_volunteer_app(db: Session, mission_id: int, volunteer_id: int) -> Application:
    app = (
        db.query(Application)
        .join(MissionRole)
        .filter(
            MissionRole.mission_id == mission_id,
            Application.volunteer_id == volunteer_id,
            Application.status == "confirmed",
        )
        .first()
    )
    if not app:
        raise HTTPException(
            status_code=403,
            detail="Only confirmed volunteers who participated in this mission can submit or receive participation feedback.",
        )
    att = db.query(Attendance).filter(Attendance.assignment_id == app.id).first()
    if not att or att.status not in ("verified", "checked_out"):
        raise HTTPException(
            status_code=403,
            detail="Feedback is only available for volunteers with verified/completed mission attendance.",
        )
    return app


# -------------------------------------------------------------
# VOLUNTEER -> ORGANISATION FEEDBACK (TASK 11.1)
# -------------------------------------------------------------

@router.post("/api/volunteer/missions/{mission_id}/feedback")
def submit_volunteer_feedback(
    mission_id: int,
    data: schemas.VolunteerFeedbackCreateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "volunteer" or not current_user.volunteer_profile:
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    vol = current_user.volunteer_profile

    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.status != "completed":
        raise HTTPException(status_code=400, detail="Feedback can only be submitted after mission completion.")

    app = _get_eligible_volunteer_app(db, mission_id, vol.id)

    for r_val, r_name in [
        (data.overall_rating, "overall_rating"),
        (data.coordination_rating, "coordination_rating"),
        (data.communication_rating, "communication_rating"),
        (data.task_clarity_rating, "task_clarity_rating"),
        (data.support_rating, "support_rating"),
        (data.learning_rating, "learning_rating"),
    ]:
        _validate_rating(r_val, r_name)

    if data.written_feedback and len(data.written_feedback) > MAX_FEEDBACK_CHARS:
        raise HTTPException(status_code=400, detail=f"Written feedback cannot exceed {MAX_FEEDBACK_CHARS} characters.")

    existing = (
        db.query(VolunteerFeedback)
        .filter(VolunteerFeedback.mission_id == mission_id, VolunteerFeedback.volunteer_id == vol.id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="You have already submitted feedback for this mission.")

    fb = VolunteerFeedback(
        mission_id=mission.id,
        volunteer_id=vol.id,
        org_id=mission.org_id,
        application_id=app.id,
        overall_rating=data.overall_rating,
        coordination_rating=data.coordination_rating,
        communication_rating=data.communication_rating,
        task_clarity_rating=data.task_clarity_rating,
        support_rating=data.support_rating,
        learning_rating=data.learning_rating,
        written_feedback=data.written_feedback.strip() if data.written_feedback else None,
        would_volunteer_again=data.would_volunteer_again,
    )
    db.add(fb)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate feedback blocked.")

    if mission.organisation and mission.organisation.user_id:
        create_notification(
            db=db,
            recipient_user_id=mission.organisation.user_id,
            notification_type="volunteer_feedback_submitted",
            title="New Volunteer Mission Feedback",
            message=f"{vol.name} submitted feedback ({data.overall_rating}/5) for '{mission.title}'.",
            related_mission_id=mission.id,
            action_url="/org/feedback",
            event_key=f"vol_fb_{mission.id}_{vol.id}",
        )

    db.commit()
    db.refresh(fb)
    return {"message": "Thank you! Your mission feedback has been recorded.", "feedback_id": fb.id}


@router.get("/api/volunteer/feedback")
def get_volunteer_feedback_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "volunteer" or not current_user.volunteer_profile:
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    vol = current_user.volunteer_profile

    # Find all completed missions where volunteer has eligible participation
    apps = (
        db.query(Application)
        .join(MissionRole)
        .join(Mission)
        .filter(
            Application.volunteer_id == vol.id,
            Application.status == "confirmed",
            Mission.status == "completed",
        )
        .all()
    )

    submitted_fbs = (
        db.query(VolunteerFeedback)
        .filter(VolunteerFeedback.volunteer_id == vol.id)
        .order_by(VolunteerFeedback.created_at.desc())
        .all()
    )
    submitted_mission_ids = {f.mission_id for f in submitted_fbs}

    pending_requests = []
    for app in apps:
        m = app.role.mission
        if m.id in submitted_mission_ids:
            continue
        att = db.query(Attendance).filter(Attendance.assignment_id == app.id).first()
        if not att or att.status not in ("verified", "checked_out"):
            continue
        pending_requests.append({
            "mission_id": m.id,
            "mission_title": m.title,
            "mission_date": m.date,
            "org_name": m.organisation.org_name if m.organisation else "Community Organisation",
            "role_name": app.role.role_name,
        })

    received_fbs = (
        db.query(OrganisationFeedback)
        .filter(OrganisationFeedback.volunteer_id == vol.id)
        .order_by(OrganisationFeedback.created_at.desc())
        .all()
    )

    strengths = []
    improvements = []
    received_list = []
    for rf in received_fbs:
        if rf.punctuality_rating >= 4:
            strengths.append("Punctuality")
        if rf.task_completion_rating >= 4:
            strengths.append("Task Completion")
        if rf.teamwork_rating >= 4:
            strengths.append("Teamwork")
        if rf.communication_rating >= 4:
            strengths.append("Communication")
        if rf.punctuality_rating <= 2:
            improvements.append("Arrive earlier for mission check-in")
        if rf.task_completion_rating <= 2:
            improvements.append("Focus on completing assigned tasks")
        if rf.communication_rating <= 2:
            improvements.append("Provide proactive status updates to coordinators")

        received_list.append({
            "id": rf.id,
            "mission_id": rf.mission_id,
            "mission_title": rf.mission.title if rf.mission else "",
            "mission_date": rf.mission.date if rf.mission else "",
            "org_name": rf.organisation.org_name if rf.organisation else "",
            "overall_rating": rf.overall_rating,
            "punctuality_rating": rf.punctuality_rating,
            "task_completion_rating": rf.task_completion_rating,
            "communication_rating": rf.communication_rating,
            "teamwork_rating": rf.teamwork_rating,
            "responsibility_rating": rf.responsibility_rating,
            "learning_progress_rating": rf.learning_progress_rating,
            "observed_skills": rf.observed_skills or [],
            "constructive_feedback": rf.constructive_feedback,
            "recommended_for_future": rf.recommended_for_future,
            "created_at": rf.created_at,
        })

    submitted_list = [
        {
            "id": sf.id,
            "mission_id": sf.mission_id,
            "mission_title": sf.mission.title if sf.mission else "",
            "mission_date": sf.mission.date if sf.mission else "",
            "org_name": sf.organisation.org_name if sf.organisation else "",
            "overall_rating": sf.overall_rating,
            "coordination_rating": sf.coordination_rating,
            "communication_rating": sf.communication_rating,
            "task_clarity_rating": sf.task_clarity_rating,
            "support_rating": sf.support_rating,
            "learning_rating": sf.learning_rating,
            "written_feedback": sf.written_feedback,
            "would_volunteer_again": sf.would_volunteer_again,
            "created_at": sf.created_at,
        }
        for sf in submitted_fbs
    ]

    return {
        "pending_requests": pending_requests,
        "submitted_feedback": submitted_list,
        "received_feedback": received_list,
        "strengths": sorted(set(strengths)),
        "improvement_suggestions": sorted(set(improvements)),
    }


# -------------------------------------------------------------
# ORGANISATION -> VOLUNTEER FEEDBACK (TASK 11.2)
# -------------------------------------------------------------

@router.post("/api/organisation/missions/{mission_id}/feedback")
def submit_organisation_feedback(
    mission_id: int,
    data: schemas.OrganisationFeedbackCreateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    org = current_user.organisation_profile

    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != org.id:
        raise HTTPException(status_code=403, detail="You do not own this mission.")
    if mission.status != "completed":
        raise HTTPException(status_code=400, detail="Volunteer evaluations can only be submitted after mission completion.")

    app = _get_eligible_volunteer_app(db, mission_id, data.volunteer_id)

    for r_val, r_name in [
        (data.overall_rating, "overall_rating"),
        (data.punctuality_rating, "punctuality_rating"),
        (data.task_completion_rating, "task_completion_rating"),
        (data.communication_rating, "communication_rating"),
        (data.teamwork_rating, "teamwork_rating"),
        (data.responsibility_rating, "responsibility_rating"),
    ]:
        _validate_rating(r_val, r_name)
    _validate_rating(data.learning_progress_rating, "learning_progress_rating", required=False)

    if data.constructive_feedback and len(data.constructive_feedback) > MAX_FEEDBACK_CHARS:
        raise HTTPException(status_code=400, detail=f"Constructive feedback cannot exceed {MAX_FEEDBACK_CHARS} characters.")

    existing = (
        db.query(OrganisationFeedback)
        .filter(OrganisationFeedback.mission_id == mission_id, OrganisationFeedback.volunteer_id == data.volunteer_id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Feedback has already been submitted for this volunteer on this mission.")

    clean_skills = [s.strip() for s in (data.observed_skills or []) if s and s.strip()]
    fb = OrganisationFeedback(
        mission_id=mission.id,
        org_id=org.id,
        volunteer_id=data.volunteer_id,
        application_id=app.id,
        overall_rating=data.overall_rating,
        punctuality_rating=data.punctuality_rating,
        task_completion_rating=data.task_completion_rating,
        communication_rating=data.communication_rating,
        teamwork_rating=data.teamwork_rating,
        responsibility_rating=data.responsibility_rating,
        learning_progress_rating=data.learning_progress_rating,
        observed_skills=clean_skills,
        constructive_feedback=data.constructive_feedback.strip() if data.constructive_feedback else None,
        recommended_for_future=data.recommended_for_future,
    )
    db.add(fb)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate evaluation blocked.")

    # Record organisation-verified observed skills
    for sk in clean_skills:
        _record_skill_verification(db, data.volunteer_id, sk, "organisation_verified", mission.id, org.id, current_user.id)

    # Sync observed skills to VolunteerExperience if present
    exp = (
        db.query(VolunteerExperience)
        .filter(VolunteerExperience.mission_id == mission.id, VolunteerExperience.volunteer_id == data.volunteer_id)
        .first()
    )
    if exp:
        merged_sk = list(dict.fromkeys((exp.demonstrated_skills or []) + clean_skills))
        exp.demonstrated_skills = merged_sk

    vol = db.query(VolunteerProfile).filter(VolunteerProfile.id == data.volunteer_id).first()
    if vol and vol.user_id:
        create_notification(
            db=db,
            recipient_user_id=vol.user_id,
            notification_type="organisation_feedback_submitted",
            title="New Performance Evaluation Received",
            message=f"{org.org_name} submitted your evaluation ({data.overall_rating}/5) for '{mission.title}'.",
            related_mission_id=mission.id,
            action_url="/volunteer/feedback",
            event_key=f"org_fb_{mission.id}_{vol.id}",
        )

    db.commit()
    db.refresh(fb)
    return {"message": "Volunteer evaluation submitted successfully.", "feedback_id": fb.id}


@router.get("/api/organisation/feedback")
def get_organisation_feedback_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    org = current_user.organisation_profile

    completed_missions = (
        db.query(Mission)
        .filter(Mission.org_id == org.id, Mission.status == "completed")
        .order_by(Mission.id.desc())
        .all()
    )

    pending_evaluations = []
    completed_evaluations = []
    mission_summaries = []

    all_org_fbs = (
        db.query(OrganisationFeedback)
        .filter(OrganisationFeedback.org_id == org.id)
        .order_by(OrganisationFeedback.created_at.desc())
        .all()
    )
    evaluated_pairs = {(f.mission_id, f.volunteer_id) for f in all_org_fbs}

    for m in completed_missions:
        for role in m.roles:
            for app in role.applications:
                if app.status != "confirmed":
                    continue
                att = db.query(Attendance).filter(Attendance.assignment_id == app.id).first()
                if not att or att.status not in ("verified", "checked_out"):
                    continue
                if (m.id, app.volunteer_id) in evaluated_pairs:
                    continue

                t_assigns = (
                    db.query(TaskAssignment)
                    .join(MissionTask)
                    .filter(MissionTask.mission_id == m.id, TaskAssignment.volunteer_id == app.volunteer_id)
                    .all()
                )
                verified_tasks = sum(1 for ta in t_assigns if ta.status == "verified")
                pending_evaluations.append({
                    "mission_id": m.id,
                    "mission_title": m.title,
                    "mission_date": m.date,
                    "volunteer_id": app.volunteer_id,
                    "volunteer_name": app.volunteer.name if app.volunteer else "Volunteer",
                    "role_name": role.role_name,
                    "role_skills": role.required_skills or [],
                    "attendance_status": att.status,
                    "verified_duration_minutes": att.total_duration_minutes or 0,
                    "verified_tasks": verified_tasks,
                    "total_tasks": len(t_assigns),
                })

        vol_fbs_for_m = db.query(VolunteerFeedback).filter(VolunteerFeedback.mission_id == m.id).all()
        avg_exp = (
            round(sum(f.overall_rating for f in vol_fbs_for_m) / len(vol_fbs_for_m), 2)
            if vol_fbs_for_m
            else None
        )
        mission_summaries.append({
            "mission_id": m.id,
            "mission_title": m.title,
            "mission_date": m.date,
            "volunteer_feedback_count": len(vol_fbs_for_m),
            "avg_volunteer_experience_rating": avg_exp,
            "volunteer_comments": [
                {
                    "volunteer_name": f.volunteer.name if f.volunteer else "Volunteer",
                    "overall_rating": f.overall_rating,
                    "written_feedback": f.written_feedback,
                    "would_volunteer_again": f.would_volunteer_again,
                }
                for f in vol_fbs_for_m
            ],
        })

    for f in all_org_fbs:
        completed_evaluations.append({
            "id": f.id,
            "mission_id": f.mission_id,
            "mission_title": f.mission.title if f.mission else "",
            "volunteer_id": f.volunteer_id,
            "volunteer_name": f.volunteer.name if f.volunteer else "",
            "overall_rating": f.overall_rating,
            "punctuality_rating": f.punctuality_rating,
            "task_completion_rating": f.task_completion_rating,
            "communication_rating": f.communication_rating,
            "teamwork_rating": f.teamwork_rating,
            "responsibility_rating": f.responsibility_rating,
            "observed_skills": f.observed_skills or [],
            "constructive_feedback": f.constructive_feedback,
            "recommended_for_future": f.recommended_for_future,
            "created_at": f.created_at,
        })

    all_vol_fbs = db.query(VolunteerFeedback).filter(VolunteerFeedback.org_id == org.id).all()
    avg_org_rating = (
        round(sum(f.overall_rating for f in all_vol_fbs) / len(all_vol_fbs), 2)
        if all_vol_fbs
        else None
    )

    common_improvements = []
    if all_vol_fbs:
        if sum(f.coordination_rating for f in all_vol_fbs) / len(all_vol_fbs) < 3.5:
            common_improvements.append("Mission-day coordination")
        if sum(f.communication_rating for f in all_vol_fbs) / len(all_vol_fbs) < 3.5:
            common_improvements.append("Pre-mission communication")
        if sum(f.task_clarity_rating for f in all_vol_fbs) / len(all_vol_fbs) < 3.5:
            common_improvements.append("Task clarity & instructions")

    return {
        "pending_evaluations": pending_evaluations,
        "completed_evaluations": completed_evaluations,
        "mission_summaries": mission_summaries,
        "avg_volunteer_experience_rating": avg_org_rating,
        "common_improvement_areas": common_improvements,
    }
