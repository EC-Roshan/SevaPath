import datetime
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from models import (
    Mission,
    MissionRole,
    Application,
    Attendance,
    MissionTask,
    TaskAssignment,
    TrainingAssignment,
    TrainingProgress,
    MentoringSession,
    VolunteerExperience,
    SkillVerification,
    VolunteerAchievement,
    OrganisationFeedback,
)

ACHIEVEMENT_DEFINITIONS = {
    "first_verified_mission": (
        "First Verified Mission",
        "Completed your first community mission with organisation-verified attendance.",
    ),
    "five_completed_missions": (
        "Five Completed Missions",
        "Demonstrated sustained civic commitment across 5 verified missions.",
    ),
    "ten_verified_hours": (
        "Ten Verified Volunteer Hours",
        "Contributed at least 10 verified hours of community service.",
    ),
    "consistent_volunteer": (
        "Consistent Volunteer",
        "Completed 3 or more verified missions with zero verified no-shows.",
    ),
    "mentor_contribution": (
        "Mentor Contribution",
        "Supported beginner volunteers by completing a mentoring session.",
    ),
}


def compute_system_experience_level(verified_missions: int, verified_hours: float) -> str:
    """
    System-derived prototype experience level based on verified missions and verified hours.
    Distinct from self-reported experience_level and from team leader / mentor authorization.
    """
    if verified_missions >= 15 and verified_hours >= 60.0:
        return "Community Leader"
    if verified_missions >= 8 and verified_hours >= 30.0:
        return "Experienced Volunteer"
    if verified_missions >= 3 and verified_hours >= 10.0:
        return "Developing Volunteer"
    return "Beginner"


def _award_achievement_if_missing(db: Session, volunteer_id: int, key: str):
    existing = (
        db.query(VolunteerAchievement)
        .filter(
            VolunteerAchievement.volunteer_id == volunteer_id,
            VolunteerAchievement.achievement_key == key,
        )
        .first()
    )
    if existing:
        return
    title, desc = ACHIEVEMENT_DEFINITIONS[key]
    ach = VolunteerAchievement(
        volunteer_id=volunteer_id,
        achievement_key=key,
        title=title,
        description=desc,
    )
    db.add(ach)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()


def evaluate_volunteer_achievements(db: Session, volunteer_id: int) -> List[VolunteerAchievement]:
    exps = db.query(VolunteerExperience).filter(VolunteerExperience.volunteer_id == volunteer_id).all()
    missions_cnt = len(exps)
    hours_total = sum(e.verified_duration_minutes for e in exps) / 60.0

    absent_cnt = (
        db.query(Attendance)
        .filter(Attendance.volunteer_id == volunteer_id, Attendance.status == "absent")
        .count()
    )
    mentor_done_cnt = (
        db.query(MentoringSession)
        .filter(MentoringSession.mentor_volunteer_id == volunteer_id, MentoringSession.status == "completed")
        .count()
    )

    if missions_cnt >= 1:
        _award_achievement_if_missing(db, volunteer_id, "first_verified_mission")
    if missions_cnt >= 5:
        _award_achievement_if_missing(db, volunteer_id, "five_completed_missions")
    if hours_total >= 10.0:
        _award_achievement_if_missing(db, volunteer_id, "ten_verified_hours")
    if missions_cnt >= 3 and absent_cnt == 0:
        _award_achievement_if_missing(db, volunteer_id, "consistent_volunteer")
    if mentor_done_cnt >= 1:
        _award_achievement_if_missing(db, volunteer_id, "mentor_contribution")

    db.flush()
    return (
        db.query(VolunteerAchievement)
        .filter(VolunteerAchievement.volunteer_id == volunteer_id)
        .order_by(VolunteerAchievement.awarded_at.desc())
        .all()
    )


def generate_verified_experience_for_mission(db: Session, mission: Mission) -> int:
    """
    Idempotently generates VolunteerExperience and SkillVerification records
    for confirmed volunteers with organisation-verified attendance on a completed mission.
    Never awards experience for unverified attendance, absences, or non-participating applicants.
    """
    if mission.status != "completed":
        return 0

    created_count = 0
    for role in mission.roles:
        for app in role.applications:
            if app.status != "confirmed":
                continue
            att = (
                db.query(Attendance)
                .filter(Attendance.assignment_id == app.id, Attendance.status == "verified")
                .first()
            )
            if not att:
                continue

            existing_exp = (
                db.query(VolunteerExperience)
                .filter(
                    VolunteerExperience.mission_id == mission.id,
                    VolunteerExperience.volunteer_id == app.volunteer_id,
                )
                .first()
            )
            if existing_exp:
                continue

            # Verified tasks for this volunteer in this mission
            verified_task_assigns = (
                db.query(TaskAssignment)
                .join(MissionTask)
                .filter(
                    MissionTask.mission_id == mission.id,
                    TaskAssignment.volunteer_id == app.volunteer_id,
                    TaskAssignment.status == "verified",
                )
                .all()
            )

            # Completed trainings for this volunteer in this mission
            completed_trainings = (
                db.query(TrainingAssignment)
                .join(TrainingProgress)
                .filter(
                    TrainingAssignment.mission_id == mission.id,
                    TrainingAssignment.volunteer_id == app.volunteer_id,
                    TrainingProgress.status == "completed",
                )
                .all()
            )
            training_titles = [ta.module.title for ta in completed_trainings if ta.module]

            # Demonstrated skills from verified tasks or org feedback
            demonstrated = []
            if len(verified_task_assigns) > 0:
                demonstrated.extend(role.required_skills or [])
            org_fb = (
                db.query(OrganisationFeedback)
                .filter(
                    OrganisationFeedback.mission_id == mission.id,
                    OrganisationFeedback.volunteer_id == app.volunteer_id,
                )
                .first()
            )
            if org_fb and org_fb.observed_skills:
                for sk in org_fb.observed_skills:
                    if sk not in demonstrated:
                        demonstrated.append(sk)

            exp = VolunteerExperience(
                volunteer_id=app.volunteer_id,
                mission_id=mission.id,
                org_id=mission.org_id,
                application_id=app.id,
                role_name=role.role_name,
                mission_completion_date=mission.date,
                verified_duration_minutes=max(0, int(att.total_duration_minutes or 0)),
                verified_tasks_count=len(verified_task_assigns),
                demonstrated_skills=demonstrated,
                completed_training_titles=training_titles,
            )
            db.add(exp)
            db.flush()
            created_count += 1

            # Record SkillVerifications with explicit evidence source
            if len(verified_task_assigns) > 0:
                for sk in (role.required_skills or []):
                    _record_skill_verification(db, app.volunteer_id, sk, "verified_task", mission.id, mission.org_id)
            for ta in completed_trainings:
                if ta.module:
                    _record_skill_verification(
                        db, app.volunteer_id, f"Training: {ta.module.title}", "training_completed", mission.id, mission.org_id
                    )

            evaluate_volunteer_achievements(db, app.volunteer_id)

    db.flush()
    return created_count


def _record_skill_verification(
    db: Session,
    volunteer_id: int,
    skill_name: str,
    evidence_source: str,
    mission_id: int,
    org_id: int,
    verified_by_user_id: int = None,
):
    clean = str(skill_name).strip()
    if not clean:
        return
    existing = (
        db.query(SkillVerification)
        .filter(
            SkillVerification.volunteer_id == volunteer_id,
            SkillVerification.skill_name == clean,
            SkillVerification.evidence_source == evidence_source,
            SkillVerification.mission_id == mission_id,
        )
        .first()
    )
    if existing:
        return
    db.add(
        SkillVerification(
            volunteer_id=volunteer_id,
            skill_name=clean,
            evidence_source=evidence_source,
            mission_id=mission_id,
            org_id=org_id,
            verified_by_user_id=verified_by_user_id,
        )
    )
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
