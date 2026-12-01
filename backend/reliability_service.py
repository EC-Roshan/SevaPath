import datetime
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

import config
from models import (
    Application,
    Attendance,
    TaskAssignment,
    MissionTask,
    VolunteerExperience,
)

JUSTIFIED_CANCEL_KEYWORDS = (
    "approved",
    "justified",
    "medical",
    "emergency",
    "rescheduled",
    "bereavement",
)


def _is_justified_cancellation(reason: Optional[str]) -> bool:
    if not reason:
        return False
    low = reason.lower()
    return any(kw in low for kw in JUSTIFIED_CANCEL_KEYWORDS)


def calculate_volunteer_reliability(db: Session, volunteer_id: int) -> Dict[str, Any]:
    """
    Task 13.1 & 13.2: Deterministic, explainable reliability calculation (0-100)
    using verified historical participation records only.
    Excludes org-cancelled missions, unaccepted invitations, unactivated backups,
    justified cancellations, rescheduling declines, and unverified attendance.
    """
    apps = db.query(Application).filter(Application.volunteer_id == volunteer_id).all()

    verified_attended = 0
    absent_count = 0
    unexcused_cancellations = 0
    punctuality_scores = []
    total_assigned_tasks = 0
    verified_tasks = 0

    for app in apps:
        mission = app.role.mission if app.role else None
        if not mission:
            continue
        # Exclude org-cancelled missions
        if mission.status == "cancelled":
            continue
        # Exclude unaccepted invitations, unactivated backups, and rescheduling declines
        if app.status in ("invited", "standby", "selected_backup", "not_selected", "applied", "awaiting_confirmation"):
            continue
        if app.status == "declined":
            # Rescheduling declined by volunteer is excluded
            continue

        if app.status == "cancelled":
            if app.needs_reconfirmation or _is_justified_cancellation(app.cancellation_reason):
                continue
            if app.assignment_type == "primary":
                unexcused_cancellations += 1
            continue

        if app.status == "confirmed" and mission.status == "completed":
            att = db.query(Attendance).filter(Attendance.assignment_id == app.id).first()
            if not att or att.status not in ("verified", "absent"):
                # Unverified attendance is excluded
                continue

            if att.status == "verified":
                verified_attended += 1
                # Factor 2: Objective verified punctuality from check_in_time vs mission start_time (IST)
                if att.check_in_time and mission.date and mission.start_time:
                    try:
                        mission_start_ist = datetime.datetime.strptime(
                            f"{str(mission.date).strip()} {str(mission.start_time).strip()}",
                            "%Y-%m-%d %H:%M",
                        )
                        check_in_ist = att.check_in_time + datetime.timedelta(hours=5, minutes=30)
                        delay_minutes = (check_in_ist - mission_start_ist).total_seconds() / 60.0
                        if delay_minutes <= 5:
                            punctuality_scores.append(20.0)
                        elif delay_minutes <= 15:
                            punctuality_scores.append(16.0)
                        elif delay_minutes <= 30:
                            punctuality_scores.append(10.0)
                        else:
                            punctuality_scores.append(4.0)
                    except ValueError:
                        punctuality_scores.append(16.0)
                else:
                    punctuality_scores.append(16.0)  # Neutral baseline when check-in timestamp is absent

                t_assigns = (
                    db.query(TaskAssignment)
                    .join(MissionTask)
                    .filter(
                        MissionTask.mission_id == mission.id,
                        TaskAssignment.volunteer_id == volunteer_id,
                        MissionTask.status != "cancelled",
                    )
                    .all()
                )
                total_assigned_tasks += len(t_assigns)
                verified_tasks += sum(1 for ta in t_assigns if ta.status == "verified")
            elif att.status == "absent":
                absent_count += 1

    resolved_outcomes = verified_attended + absent_count + unexcused_cancellations
    min_outcomes = config.RELIABILITY_MIN_OUTCOMES

    if resolved_outcomes == 0:
        return {
            "reliability_score": None,
            "confidence": "new_volunteer",
            "confidence_label": "New Volunteer (Not Yet Established)",
            "resolved_outcomes": 0,
            "min_outcomes_required": min_outcomes,
            "reliability_adjustment": 0.0,
            "factors": None,
        }

    # Factor 1: Attendance consistency (40 pts)
    expected_attendance = verified_attended + absent_count
    attendance_pts = (verified_attended / expected_attendance) * 40.0 if expected_attendance > 0 else 0.0

    # Factor 2: Punctuality (20 pts)
    punctuality_pts = (sum(punctuality_scores) / len(punctuality_scores)) if punctuality_scores else 0.0

    # Factor 3: Verified task completion (25 pts)
    if total_assigned_tasks > 0:
        task_pts = (verified_tasks / total_assigned_tasks) * 25.0
    elif verified_attended > 0:
        task_pts = 20.0  # Neutral when no individual tasks were logged
    else:
        task_pts = 0.0

    # Factor 4: Commitment fulfilment (15 pts)
    commitment_pts = (verified_attended / resolved_outcomes) * 15.0

    total_reliability = round(min(100.0, max(0.0, attendance_pts + punctuality_pts + task_pts + commitment_pts)), 1)

    if resolved_outcomes < min_outcomes:
        confidence = "limited_history"
        confidence_label = f"Limited History ({resolved_outcomes}/{min_outcomes} outcomes)"
        adjustment = 0.0
    else:
        confidence = "established_history"
        confidence_label = f"Established History ({resolved_outcomes} outcomes)"
        adjustment = round(0.05 * (total_reliability - 50.0), 2)
        adjustment = max(-2.5, min(2.5, adjustment))

    return {
        "reliability_score": total_reliability,
        "confidence": confidence,
        "confidence_label": confidence_label,
        "resolved_outcomes": resolved_outcomes,
        "min_outcomes_required": min_outcomes,
        "reliability_adjustment": adjustment,
        "factors": {
            "attendance_consistency": round(attendance_pts, 1),
            "punctuality": round(punctuality_pts, 1),
            "verified_task_completion": round(task_pts, 1),
            "commitment_fulfilment": round(commitment_pts, 1),
        },
    }


def apply_reliability_ranking(base_match_score: float, reliability_info: Dict[str, Any]) -> float:
    adj = float(reliability_info.get("reliability_adjustment") or 0.0)
    return round(max(0.0, min(100.0, base_match_score + adj)), 1)


def get_volunteer_verified_evidence(db: Session, volunteer_id: int) -> Dict[str, Any]:
    exps = db.query(VolunteerExperience).filter(VolunteerExperience.volunteer_id == volunteer_id).all()
    skills = set()
    for e in exps:
        for s in (e.demonstrated_skills or []):
            skills.add(s)
    return {
        "verified_missions_count": len(exps),
        "verified_hours": round(sum(e.verified_duration_minutes for e in exps) / 60.0, 2),
        "verified_skills": sorted(skills),
    }
