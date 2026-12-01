from typing import Dict, Any, Tuple
from sqlalchemy.orm import Session

from models import (
    Application,
    TrainingAssignment,
    TrainingProgress,
    MentoringSession,
    Mission,
)


def compute_assignment_readiness(db: Session, application: Application) -> Dict[str, Any]:
    """
    Computes volunteer readiness for a specific mission assignment.
    Statuses: 'pending', 'training_required', 'mentor_support_required', 'ready'.
    Volunteers who do not require training or mentoring are not blocked unnecessarily.
    """
    mission_id = application.role.mission_id if application.role else None
    vol_id = application.volunteer_id

    # Fetch training assignments for this volunteer & mission
    t_assignments = []
    if mission_id:
        t_assignments = (
            db.query(TrainingAssignment)
            .filter(
                TrainingAssignment.volunteer_id == vol_id,
                TrainingAssignment.mission_id == mission_id,
            )
            .all()
        )

    required_total = 0
    required_completed = 0
    for ta in t_assignments:
        if ta.module and ta.module.is_required:
            required_total += 1
            prog = ta.progress
            if prog and prog.status == "completed":
                required_completed += 1

    # Fetch mentoring session for this beginner & mission
    mentoring = None
    if mission_id:
        mentoring = (
            db.query(MentoringSession)
            .filter(
                MentoringSession.mission_id == mission_id,
                MentoringSession.beginner_volunteer_id == vol_id,
            )
            .first()
        )

    is_confirmed = application.status == "confirmed" and not application.needs_reconfirmation
    training_ok = (required_total == 0) or (required_completed >= required_total)
    mentoring_ok = (mentoring is None) or (mentoring.status == "completed")

    if not is_confirmed:
        readiness = "pending"
    elif not training_ok:
        readiness = "training_required"
    elif not mentoring_ok:
        readiness = "mentor_support_required"
    else:
        readiness = "ready"

    if application.readiness_status != readiness:
        application.readiness_status = readiness

    return {
        "readiness_status": readiness,
        "is_confirmed": is_confirmed,
        "required_training_total": required_total,
        "required_training_completed": required_completed,
        "training_ok": training_ok,
        "has_mentor_session": mentoring is not None,
        "mentoring_status": mentoring.status if mentoring else None,
        "mentoring_ok": mentoring_ok,
        "checklist_completed": bool(application.checklist_completed),
    }


def check_mission_ready_for_execution(db: Session, mission: Mission) -> Tuple[bool, str]:
    """
    Task 6.5: A mission must not transition to Ready unless its required primary positions
    are filled by confirmed volunteers who satisfy applicable preparation requirements.
    """
    if not mission.roles:
        return False, "Mission has no defined roles."

    for role in mission.roles:
        needed = max(1, int(role.people_needed or 1))
        confirmed_primary_apps = (
            db.query(Application)
            .filter(
                Application.mission_role_id == role.id,
                Application.status == "confirmed",
                Application.assignment_type == "primary",
            )
            .all()
        )

        ready_count = 0
        not_ready_names = []
        for app in confirmed_primary_apps:
            r_info = compute_assignment_readiness(db, app)
            if r_info["readiness_status"] == "ready":
                ready_count += 1
            else:
                v_name = app.volunteer.name if app.volunteer else f"Volunteer #{app.volunteer_id}"
                not_ready_names.append(f"{v_name} ({r_info['readiness_status'].replace('_', ' ')})")

        if len(confirmed_primary_apps) < needed:
            return (
                False,
                f"Role '{role.role_name}' only has {len(confirmed_primary_apps)}/{needed} confirmed primary volunteers.",
            )
        if ready_count < needed:
            return (
                False,
                f"Role '{role.role_name}' has unready primary volunteers: {', '.join(not_ready_names)}.",
            )

    return True, "All primary positions are filled by confirmed and ready volunteers."
