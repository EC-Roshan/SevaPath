import datetime
from typing import Optional, Dict, Any, Tuple, List
from fastapi import HTTPException
from sqlalchemy.orm import Session
from matching import parse_time_to_minutes, missions_time_overlap

VALID_MISSION_STATUSES = [
    "draft",
    "published",
    "recruiting",
    "preparing",
    "ready",
    "in_progress",
    "completed",
    "cancelled",
]

ACTIVE_RECRUITING_STATUSES = {"published", "recruiting"}

ALLOWED_STATUS_TRANSITIONS = {
    "draft": {"published", "recruiting", "cancelled"},
    "published": {"recruiting", "preparing", "cancelled"},
    "recruiting": {"preparing", "ready", "cancelled"},
    "preparing": {"recruiting", "ready", "cancelled"},
    "ready": {"in_progress", "preparing", "cancelled"},
    "in_progress": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def parse_iso_date(date_str: Optional[str], field_name: str = "date") -> datetime.date:
    if not date_str:
        raise HTTPException(status_code=400, detail=f"{field_name} is required (YYYY-MM-DD).")
    try:
        return datetime.date.fromisoformat(str(date_str).strip())
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} format '{date_str}'. Expected YYYY-MM-DD.")


def validate_mission_dates_and_times(
    date_str: str,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    application_deadline: Optional[str] = None,
    allow_past_date: bool = False,
) -> Tuple[datetime.date, Optional[datetime.date]]:
    today = datetime.date.today()
    mission_date = parse_iso_date(date_str, "mission date")
    if not allow_past_date and mission_date < today:
        raise HTTPException(status_code=400, detail="Mission date cannot be in the past.")

    if start_time or end_time:
        if not (start_time and end_time):
            raise HTTPException(status_code=400, detail="Both start_time and end_time must be provided together.")
        s_min = parse_time_to_minutes(start_time)
        e_min = parse_time_to_minutes(end_time)
        if s_min is None or e_min is None:
            raise HTTPException(status_code=400, detail="Invalid start_time or end_time format. Use HH:MM (24-hour).")
        if e_min <= s_min:
            raise HTTPException(status_code=400, detail="Mission end_time must be after start_time.")

    deadline_date = None
    if application_deadline:
        deadline_date = parse_iso_date(application_deadline, "application_deadline")
        if deadline_date > mission_date:
            raise HTTPException(status_code=400, detail="Application deadline cannot be after the mission date.")

    return mission_date, deadline_date


def validate_mission_open_for_applications(mission) -> None:
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")

    if mission.status not in ACTIVE_RECRUITING_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Mission is currently '{mission.status}' and is not accepting applications."
        )

    today = datetime.date.today()
    mission_date = parse_iso_date(mission.date, "mission date")
    if mission_date < today:
        raise HTTPException(status_code=400, detail="Cannot apply to a past or expired mission.")

    if getattr(mission, "application_deadline", None):
        deadline = parse_iso_date(mission.application_deadline, "application_deadline")
        if today > deadline:
            raise HTTPException(status_code=400, detail="The application deadline for this mission has passed.")


def check_volunteer_schedule_conflict(
    db: Session,
    volunteer_id: int,
    target_mission,
    target_role_id: Optional[int] = None,
    exclude_application_id: Optional[int] = None,
) -> Optional[str]:
    """
    Checks if the volunteer already has a confirmed (selected_primary / selected_backup)
    assignment on the same mission (different role) or an overlapping mission on the same date/time.
    Returns a human-readable conflict message if a conflict exists, else None.
    """
    from models import Application

    existing_selected = (
        db.query(Application)
        .filter(
            Application.volunteer_id == volunteer_id,
            Application.status.in_(["selected_primary", "selected_backup"]),
        )
        .all()
    )

    target_dict = {
        "date": target_mission.date,
        "time_slot": target_mission.time_slot,
        "start_time": getattr(target_mission, "start_time", None),
        "end_time": getattr(target_mission, "end_time", None),
    }

    for app in existing_selected:
        if exclude_application_id and app.id == exclude_application_id:
            continue
        other_role = app.role
        other_mission = other_role.mission
        if other_mission.status in ("cancelled", "completed"):
            continue

        # Same mission, different role
        if other_mission.id == target_mission.id:
            if target_role_id is None or other_role.id != target_role_id:
                label = "Primary" if app.status == "selected_primary" else "Backup"
                return (
                    f"Scheduling conflict: Volunteer is already assigned as {label} "
                    f"for role '{other_role.role_name}' in this same mission."
                )
            continue

        # Different mission, overlapping date & time
        other_dict = {
            "date": other_mission.date,
            "time_slot": other_mission.time_slot,
            "start_time": getattr(other_mission, "start_time", None),
            "end_time": getattr(other_mission, "end_time", None),
        }
        if missions_time_overlap(target_dict, other_dict):
            label = "Primary" if app.status == "selected_primary" else "Backup"
            return (
                f"Scheduling conflict: Volunteer is already assigned as {label} for "
                f"'{other_role.role_name}' in '{other_mission.title}' on "
                f"{other_mission.date} ({other_mission.time_slot})."
            )

    return None
