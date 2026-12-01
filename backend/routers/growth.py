import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from auth import get_current_user
from models import (
    User,
    Mission,
    TrainingAssignment,
    TrainingProgress,
    VolunteerExperience,
    SkillVerification,
    VolunteerAchievement,
    OrganisationFeedback,
    VolunteerProfile,
)
import schemas
from growth_service import (
    compute_system_experience_level,
    evaluate_volunteer_achievements,
    _record_skill_verification,
)
from reliability_service import calculate_volunteer_reliability

router = APIRouter(tags=["Verified Experience & Growth"])


@router.get("/api/volunteer/growth")
def get_volunteer_growth_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "volunteer" or not current_user.volunteer_profile:
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    vol = current_user.volunteer_profile

    exps = (
        db.query(VolunteerExperience)
        .filter(VolunteerExperience.volunteer_id == vol.id)
        .order_by(VolunteerExperience.verified_at.desc())
        .all()
    )
    total_missions = len(exps)
    total_minutes = sum(e.verified_duration_minutes for e in exps)
    total_hours = round(total_minutes / 60.0, 2)
    orgs_served = len({e.org_id for e in exps})
    total_verified_tasks = sum(e.verified_tasks_count for e in exps)
    causes_supported = sorted({e.mission.cause for e in exps if e.mission and e.mission.cause})

    completed_trainings = (
        db.query(TrainingAssignment)
        .join(TrainingProgress)
        .filter(
            TrainingAssignment.volunteer_id == vol.id,
            TrainingProgress.status == "completed",
        )
        .count()
    )

    system_level = compute_system_experience_level(total_missions, total_hours)
    achievements = evaluate_volunteer_achievements(db, vol.id)
    reliability = calculate_volunteer_reliability(db, vol.id)

    skill_verifications = (
        db.query(SkillVerification)
        .filter(SkillVerification.volunteer_id == vol.id)
        .order_by(SkillVerification.verified_at.desc())
        .all()
    )

    # Next level progress calculation
    if system_level == "Beginner":
        next_level = "Developing Volunteer"
        next_missions_req, next_hours_req = 3, 10.0
    elif system_level == "Developing Volunteer":
        next_level = "Experienced Volunteer"
        next_missions_req, next_hours_req = 8, 30.0
    elif system_level == "Experienced Volunteer":
        next_level = "Community Leader"
        next_missions_req, next_hours_req = 15, 60.0
    else:
        next_level = None
        next_missions_req, next_hours_req = total_missions, total_hours

    received_fbs = (
        db.query(OrganisationFeedback)
        .filter(OrganisationFeedback.volunteer_id == vol.id)
        .order_by(OrganisationFeedback.created_at.desc())
        .all()
    )

    db.commit()
    return {
        "volunteer_id": vol.id,
        "volunteer_name": vol.name,
        "self_reported_experience_level": vol.experience_level,
        "system_experience_level": system_level,
        "level_note": "System-derived prototype level based on verified missions and hours (distinct from team leader or mentor authorization).",
        "next_level": next_level,
        "next_missions_req": next_missions_req,
        "next_hours_req": next_hours_req,
        "stats": {
            "total_completed_missions": total_missions,
            "total_verified_hours": total_hours,
            "organisations_served": orgs_served,
            "total_verified_tasks": total_verified_tasks,
            "completed_training_modules": completed_trainings,
            "causes_supported": causes_supported,
        },
        "reliability": reliability,
        "verified_experiences": [
            {
                "id": e.id,
                "mission_id": e.mission_id,
                "mission_title": e.mission.title if e.mission else "",
                "cause": e.mission.cause if e.mission else "",
                "org_name": e.organisation.org_name if e.organisation else "",
                "role_name": e.role_name,
                "mission_completion_date": e.mission_completion_date,
                "verified_hours": round(e.verified_duration_minutes / 60.0, 2),
                "verified_duration_minutes": e.verified_duration_minutes,
                "verified_tasks_count": e.verified_tasks_count,
                "demonstrated_skills": e.demonstrated_skills or [],
                "completed_training_titles": e.completed_training_titles or [],
                "verified_at": e.verified_at,
            }
            for e in exps
        ],
        "skills_development": {
            "self_reported": vol.skills or [],
            "verified_evidence": [
                {
                    "id": sv.id,
                    "skill_name": sv.skill_name,
                    "evidence_source": sv.evidence_source,
                    "mission_id": sv.mission_id,
                    "verified_at": sv.verified_at,
                }
                for sv in skill_verifications
            ],
        },
        "achievements": [
            {
                "id": a.id,
                "achievement_key": a.achievement_key,
                "title": a.title,
                "description": a.description,
                "awarded_at": a.awarded_at,
            }
            for a in achievements
        ],
        "feedback_received": [
            {
                "id": f.id,
                "mission_title": f.mission.title if f.mission else "",
                "org_name": f.organisation.org_name if f.organisation else "",
                "overall_rating": f.overall_rating,
                "constructive_feedback": f.constructive_feedback,
                "observed_skills": f.observed_skills or [],
                "created_at": f.created_at,
            }
            for f in received_fbs
        ],
    }


@router.get("/api/volunteer/contribution-summary")
def get_printable_contribution_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = get_volunteer_growth_dashboard(current_user, db)
    verified_skills = sorted({
        sv["skill_name"]
        for sv in data["skills_development"]["verified_evidence"]
        if sv["evidence_source"] in ("verified_task", "organisation_verified")
    })
    return {
        "record_label": "SevaPath Prototype Contribution Record (Not an official government or academic certificate)",
        "generated_at": datetime.datetime.utcnow().isoformat(),
        "volunteer_name": data["volunteer_name"],
        "system_experience_level": data["system_experience_level"],
        "completed_missions": data["stats"]["total_completed_missions"],
        "verified_hours": data["stats"]["total_verified_hours"],
        "organisations_served": data["stats"]["organisations_served"],
        "causes_supported": data["stats"]["causes_supported"],
        "verified_skills": verified_skills,
        "achievements": data["achievements"],
        "experiences": data["verified_experiences"],
    }


@router.post("/api/organisation/skills/verify")
def org_verify_volunteer_skill(
    data: schemas.SkillVerifySchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    org = current_user.organisation_profile

    vol = db.query(VolunteerProfile).filter(VolunteerProfile.id == data.volunteer_id).first()
    if not vol:
        raise HTTPException(status_code=404, detail="Volunteer not found.")

    if data.mission_id:
        mission = db.query(Mission).filter(Mission.id == data.mission_id, Mission.org_id == org.id).first()
        if not mission or mission.status != "completed":
            raise HTTPException(status_code=400, detail="Skill verification requires a completed mission owned by your organisation.")
        exp = (
            db.query(VolunteerExperience)
            .filter(VolunteerExperience.mission_id == mission.id, VolunteerExperience.volunteer_id == vol.id)
            .first()
        )
        if not exp:
            raise HTTPException(status_code=403, detail="Volunteer has no verified participation record on this mission.")

    _record_skill_verification(
        db=db,
        volunteer_id=vol.id,
        skill_name=data.skill_name,
        evidence_source="organisation_verified",
        mission_id=data.mission_id,
        org_id=org.id,
        verified_by_user_id=current_user.id,
    )
    db.commit()
    return {"message": f"Skill '{data.skill_name}' verified for {vol.name}."}
