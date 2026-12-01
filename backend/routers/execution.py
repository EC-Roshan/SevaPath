import datetime
from zoneinfo import ZoneInfo
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import config
from database import get_db
from auth import get_current_user
from models import (
    User,
    Mission,
    MissionRole,
    Application,
    Attendance,
    MissionTask,
    TaskAssignment,
    VolunteerProfile,
)
import schemas
from readiness_service import compute_assignment_readiness
from backup_service import activate_backup_for_vacancy
from notification_service import create_notification
from growth_service import generate_verified_experience_for_mission

router = APIRouter(tags=["Mission Day, Attendance & Tasks"])

try:
    IST = ZoneInfo("Asia/Kolkata")
except Exception:
    IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30), name="Asia/Kolkata")


def _get_org_mission(mission_id: int, current_user: User, db: Session) -> Mission:
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized to manage this mission.")
    return mission


def _get_vol(current_user: User) -> VolunteerProfile:
    if current_user.role != "volunteer" or not current_user.volunteer_profile:
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    return current_user.volunteer_profile


def _check_in_window_allowed(mission: Mission) -> bool:
    if config.ALLOW_DEMO_ATTENDANCE_WINDOW or getattr(mission, "demo_attendance_override", False):
        return True
    today_ist = datetime.datetime.now(IST).date()
    try:
        m_date = datetime.date.fromisoformat(str(mission.date).strip())
    except ValueError:
        return False
    return m_date == today_ist


def validate_mission_completion(db: Session, mission: Mission) -> None:
    """
    Task 10.7: Enforces strict mission completion rules.
    """
    if mission.status != "in_progress":
        raise HTTPException(
            status_code=400,
            detail=f"Mission must be 'in_progress' before completing (current: '{mission.status}').",
        )

    if not (config.ALLOW_DEMO_ATTENDANCE_WINDOW or getattr(mission, "demo_attendance_override", False)):
        today_ist = datetime.datetime.now(IST).date()
        m_date = datetime.date.fromisoformat(str(mission.date).strip())
        if m_date > today_ist:
            raise HTTPException(
                status_code=400,
                detail="Cannot mark a future mission as completed before its scheduled date.",
            )

    confirmed_primary_apps = (
        db.query(Application)
        .join(MissionRole)
        .filter(
            MissionRole.mission_id == mission.id,
            Application.status == "confirmed",
            Application.assignment_type == "primary",
        )
        .all()
    )
    if not confirmed_primary_apps:
        raise HTTPException(status_code=400, detail="Cannot complete mission without confirmed primary volunteers.")

    for app in confirmed_primary_apps:
        att = db.query(Attendance).filter(Attendance.assignment_id == app.id).first()
        if not att or att.status not in ("verified", "absent"):
            v_name = app.volunteer.name if app.volunteer else f"Volunteer #{app.volunteer_id}"
            raise HTTPException(
                status_code=400,
                detail=f"Attendance for {v_name} must be verified (or marked absent) before completing the mission.",
            )

    tasks = db.query(MissionTask).filter(MissionTask.mission_id == mission.id).all()
    for t in tasks:
        if t.status not in ("verified", "cancelled"):
            raise HTTPException(
                status_code=400,
                detail=f"Task '{t.title}' is currently '{t.status}'. Verify or explicitly resolve/cancel all tasks before completing.",
            )


# -------------------------------------------------------------
# MISSION DAY DASHBOARD (TASK 10.1)
# -------------------------------------------------------------

@router.patch("/api/missions/{mission_id}/demo-attendance-override")
def toggle_demo_attendance_override(
    mission_id: int,
    enabled: bool = True,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = _get_org_mission(mission_id, current_user, db)
    mission.demo_attendance_override = bool(enabled)
    db.commit()
    return {
        "mission_id": mission.id,
        "demo_attendance_override": mission.demo_attendance_override,
        "message": f"Demo attendance timing override {'enabled' if enabled else 'disabled'} for '{mission.title}'.",
    }


@router.get("/api/missions/{mission_id}/mission-day")
def get_mission_day_dashboard(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = _get_org_mission(mission_id, current_user, db)

    confirmed_primary = []
    standby_vols = []
    ready_count = 0
    checked_in_count = 0
    checked_out_count = 0
    verified_count = 0
    absent_count = 0

    for role in mission.roles:
        for app in role.applications:
            att = db.query(Attendance).filter(Attendance.assignment_id == app.id).first()
            r_info = compute_assignment_readiness(db, app)
            att_status = att.status if att else "not_checked_in"

            entry = {
                "application_id": app.id,
                "volunteer_id": app.volunteer_id,
                "volunteer_name": app.volunteer.name if app.volunteer else "Volunteer",
                "role_id": role.id,
                "role_name": role.role_name,
                "assignment_type": app.assignment_type or "primary",
                "status": app.status,
                "readiness_status": r_info["readiness_status"],
                "attendance_id": att.id if att else None,
                "attendance_status": att_status,
                "check_in_time": att.check_in_time if att else None,
                "check_out_time": att.check_out_time if att else None,
                "total_duration_minutes": att.total_duration_minutes if att else None,
                "remarks": att.remarks if att else None,
            }

            if app.status == "confirmed" and (app.assignment_type == "primary" or app.assignment_type is None):
                confirmed_primary.append(entry)
                if r_info["readiness_status"] == "ready":
                    ready_count += 1
                if att_status == "checked_in":
                    checked_in_count += 1
                elif att_status == "checked_out":
                    checked_out_count += 1
                elif att_status == "verified":
                    verified_count += 1
                elif att_status == "absent":
                    absent_count += 1
            elif app.status in ("standby", "selected_backup"):
                standby_vols.append(entry)

    tasks = db.query(MissionTask).filter(MissionTask.mission_id == mission.id).order_by(MissionTask.id.asc()).all()
    tasks_data = []
    completed_or_verified_tasks = 0
    for t in tasks:
        if t.status in ("completed", "verified"):
            completed_or_verified_tasks += 1
        tasks_data.append({
            "id": t.id,
            "mission_role_id": t.mission_role_id,
            "role_name": t.role.role_name if t.role else "General",
            "title": t.title,
            "description": t.description,
            "priority": t.priority,
            "status": t.status,
            "resolution_note": t.resolution_note,
            "assignees": [
                {
                    "task_assignment_id": ta.id,
                    "volunteer_id": ta.volunteer_id,
                    "volunteer_name": ta.volunteer.name if ta.volunteer else "Volunteer",
                    "status": ta.status,
                    "completion_note": ta.completion_note,
                }
                for ta in t.assignments
            ],
        })

    db.commit()
    return {
        "mission": {
            "id": mission.id,
            "title": mission.title,
            "date": mission.date,
            "time_slot": mission.time_slot,
            "location": f"{mission.neighbourhood_name}, {mission.city}",
            "status": mission.status,
            "demo_attendance_override": bool(getattr(mission, "demo_attendance_override", False)),
            "completed_at": mission.completed_at,
            "completion_notes": mission.completion_notes,
        },
        "metrics": {
            "confirmed_primary_count": len(confirmed_primary),
            "standby_count": len(standby_vols),
            "ready_count": ready_count,
            "checked_in_count": checked_in_count,
            "checked_out_count": checked_out_count,
            "verified_count": verified_count,
            "absent_count": absent_count,
            "total_tasks": len(tasks_data),
            "completed_tasks": completed_or_verified_tasks,
        },
        "confirmed_primary": confirmed_primary,
        "standby_volunteers": standby_vols,
        "tasks": tasks_data,
    }


# -------------------------------------------------------------
# ATTENDANCE ENDPOINTS (TASK 10.2, 10.3, 10.6)
# -------------------------------------------------------------

@router.post("/api/volunteer/assignments/{application_id}/check-in")
def volunteer_check_in(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol(current_user)
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    if app.volunteer_id != vol.id:
        raise HTTPException(status_code=403, detail="You can only check in for your own assignment.")
    if app.status != "confirmed":
        raise HTTPException(status_code=400, detail="Only confirmed assignments can check in.")

    r_info = compute_assignment_readiness(db, app)
    if r_info["readiness_status"] != "ready":
        raise HTTPException(
            status_code=400,
            detail=f"Required preparation is not complete (current readiness: {r_info['readiness_status']}).",
        )

    mission = app.role.mission
    if mission.status != "in_progress":
        raise HTTPException(
            status_code=400,
            detail=f"Check-in is allowed only when mission is 'in_progress' (current: '{mission.status}').",
        )
    if not _check_in_window_allowed(mission):
        raise HTTPException(
            status_code=400,
            detail="Check-in window is not open yet (mission date has not arrived). Enable demo override for off-date testing.",
        )

    existing = db.query(Attendance).filter(Attendance.assignment_id == app.id).first()
    if existing:
        if existing.status in ("checked_in", "checked_out", "verified"):
            raise HTTPException(status_code=409, detail=f"Duplicate check-in blocked (current status: {existing.status}).")
        existing.status = "checked_in"
        existing.check_in_time = datetime.datetime.utcnow()
        att = existing
    else:
        att = Attendance(
            mission_id=mission.id,
            volunteer_id=vol.id,
            assignment_id=app.id,
            check_in_time=datetime.datetime.utcnow(),
            status="checked_in",
        )
        db.add(att)

    db.commit()
    db.refresh(att)
    return {"message": "Checked in successfully!", "attendance_id": att.id, "status": att.status, "check_in_time": att.check_in_time}


@router.post("/api/volunteer/assignments/{application_id}/check-out")
def volunteer_check_out(
    application_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol(current_user)
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Assignment not found.")
    if app.volunteer_id != vol.id:
        raise HTTPException(status_code=403, detail="You can only check out for your own assignment.")

    att = db.query(Attendance).filter(Attendance.assignment_id == app.id).first()
    if not att or att.status != "checked_in" or not att.check_in_time:
        raise HTTPException(status_code=400, detail="Check-out is only allowed after checking in.")

    now = datetime.datetime.utcnow()
    if now < att.check_in_time:
        raise HTTPException(status_code=400, detail="Invalid check-out time before check-in time.")

    duration_mins = max(1, int((now - att.check_in_time).total_seconds() // 60))
    att.check_out_time = now
    att.total_duration_minutes = duration_mins
    att.status = "checked_out"
    db.commit()
    db.refresh(att)
    return {
        "message": "Checked out successfully!",
        "attendance_id": att.id,
        "status": att.status,
        "total_duration_minutes": att.total_duration_minutes,
    }


@router.patch("/api/organisation/attendance/{attendance_id}")
def org_verify_or_correct_attendance(
    attendance_id: int,
    data: schemas.AttendanceActionSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    att = db.query(Attendance).filter(Attendance.id == attendance_id).first()
    if not att or att.mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=404, detail="Attendance record not found.")

    target_status = data.status or "verified"
    if target_status not in ("checked_in", "checked_out", "verified", "absent"):
        raise HTTPException(status_code=400, detail="Invalid attendance status.")

    if target_status == "verified" and not att.check_in_time:
        raise HTTPException(status_code=400, detail="Cannot verify attendance without a check-in record.")

    if target_status == "verified" and not att.check_out_time:
        now = datetime.datetime.utcnow()
        att.check_out_time = now
        att.total_duration_minutes = max(1, int((now - att.check_in_time).total_seconds() // 60))

    att.status = target_status
    if data.remarks is not None:
        att.remarks = data.remarks
    if data.correction_reason is not None:
        att.correction_reason = data.correction_reason
    if target_status == "verified":
        att.verified_by = current_user.id
        att.verified_at = datetime.datetime.utcnow()

    db.commit()
    return {"message": f"Attendance updated to '{att.status}'.", "status": att.status}


@router.post("/api/organisation/assignments/{application_id}/mark-absent")
def org_mark_volunteer_absent(
    application_id: int,
    data: Optional[schemas.AttendanceActionSchema] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app or app.role.mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=404, detail="Assignment not found.")

    mission = app.role.mission
    att = db.query(Attendance).filter(Attendance.assignment_id == app.id).first()
    if not att:
        att = Attendance(
            mission_id=mission.id,
            volunteer_id=app.volunteer_id,
            assignment_id=app.id,
        )
        db.add(att)

    att.status = "absent"
    att.remarks = (data.remarks if data and data.remarks else "Marked absent by organisation")
    att.verified_by = current_user.id
    att.verified_at = datetime.datetime.utcnow()

    backup_res = None
    if app.assignment_type == "primary" and mission.status in ("ready", "in_progress"):
        backup_res = activate_backup_for_vacancy(db, app, "absent")

    db.commit()
    return {"message": "Volunteer marked as absent.", "backup_activation": backup_res}


# -------------------------------------------------------------
# TASK MANAGEMENT & VOLUNTEER ACTIVE MISSION (TASK 10.4 - 10.5)
# -------------------------------------------------------------

@router.post("/api/missions/{mission_id}/tasks")
def create_mission_task(
    mission_id: int,
    data: schemas.MissionTaskCreateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = _get_org_mission(mission_id, current_user, db)
    task = MissionTask(
        mission_id=mission.id,
        mission_role_id=data.mission_role_id,
        title=data.title.strip(),
        description=data.description,
        priority=data.priority if data.priority in ("low", "medium", "high") else "medium",
        status="pending",
    )
    db.add(task)
    db.flush()

    for vid in data.assigned_volunteer_ids:
        db.add(TaskAssignment(task_id=task.id, volunteer_id=vid, status="pending"))

    db.commit()
    db.refresh(task)
    return {"message": "Mission task created.", "task_id": task.id}


@router.patch("/api/organisation/tasks/{task_id}/reassign")
def reassign_mission_task(
    task_id: int,
    data: schemas.TaskReassignSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    task = db.query(MissionTask).filter(MissionTask.id == task_id).first()
    if not task or task.mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=404, detail="Task not found.")

    db.query(TaskAssignment).filter(TaskAssignment.task_id == task.id).delete()
    for vid in data.volunteer_ids:
        db.add(TaskAssignment(task_id=task.id, volunteer_id=vid, status="pending"))
    db.commit()
    return {"message": "Task reassigned."}


@router.patch("/api/organisation/tasks/{task_id}/resolve")
def org_verify_or_resolve_task(
    task_id: int,
    data: schemas.TaskResolutionSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    task = db.query(MissionTask).filter(MissionTask.id == task_id).first()
    if not task or task.mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=404, detail="Task not found.")
    if data.status not in ("verified", "cancelled"):
        raise HTTPException(status_code=400, detail="Status must be 'verified' or 'cancelled'.")
    if data.status == "cancelled" and not (data.resolution_note and data.resolution_note.strip()):
        raise HTTPException(status_code=400, detail="Please provide a resolution note for incomplete/cancelled tasks.")

    task.status = data.status
    task.resolution_note = data.resolution_note
    if data.status == "verified":
        for ta in task.assignments:
            ta.status = "verified"
            ta.verified_by = current_user.id
            ta.verified_at = datetime.datetime.utcnow()
    db.commit()
    return {"message": f"Task marked as '{task.status}'.", "status": task.status}


@router.get("/api/volunteer/active-mission")
def get_volunteer_active_missions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol(current_user)
    apps = (
        db.query(Application)
        .filter(Application.volunteer_id == vol.id, Application.status == "confirmed")
        .all()
    )

    active_list = []
    for app in apps:
        mission = app.role.mission
        if mission.status not in ("ready", "in_progress"):
            continue
        att = db.query(Attendance).filter(Attendance.assignment_id == app.id).first()
        r_info = compute_assignment_readiness(db, app)

        leader_name = None
        if mission.team and mission.team.leader_volunteer_id:
            lv = db.query(VolunteerProfile).filter(VolunteerProfile.id == mission.team.leader_volunteer_id).first()
            leader_name = lv.name if lv else None

        t_assigns = (
            db.query(TaskAssignment)
            .join(MissionTask)
            .filter(MissionTask.mission_id == mission.id, TaskAssignment.volunteer_id == vol.id)
            .all()
        )
        tasks = [
            {
                "task_assignment_id": ta.id,
                "task_id": ta.task_id,
                "title": ta.task.title,
                "description": ta.task.description,
                "priority": ta.task.priority,
                "status": ta.status,
                "org_task_status": ta.task.status,
                "completion_note": ta.completion_note,
            }
            for ta in t_assigns
        ]

        active_list.append({
            "application_id": app.id,
            "mission_id": mission.id,
            "mission_title": mission.title,
            "mission_description": mission.description,
            "mission_date": mission.date,
            "time_slot": mission.time_slot,
            "location": f"{mission.neighbourhood_name}, {mission.city}",
            "mission_status": mission.status,
            "role_name": app.role.role_name,
            "role_responsibilities": app.role.responsibilities,
            "team_leader_name": leader_name,
            "mentor_name": app.mentor.name if app.mentor else None,
            "attendance_status": att.status if att else "not_checked_in",
            "check_in_time": att.check_in_time if att else None,
            "check_out_time": att.check_out_time if att else None,
            "total_duration_minutes": att.total_duration_minutes if att else None,
            "readiness_status": r_info["readiness_status"],
            "tasks": tasks,
        })

    return active_list


@router.patch("/api/volunteer/task-assignments/{task_assignment_id}")
def volunteer_update_task(
    task_assignment_id: int,
    data: schemas.TaskVolunteerUpdateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol(current_user)
    ta = (
        db.query(TaskAssignment)
        .filter(TaskAssignment.id == task_assignment_id, TaskAssignment.volunteer_id == vol.id)
        .first()
    )
    if not ta:
        raise HTTPException(status_code=404, detail="Task assignment not found.")
    if data.status not in ("in_progress", "completed"):
        raise HTTPException(status_code=400, detail="Volunteers can set task status to 'in_progress' or 'completed'.")

    ta.status = data.status
    if data.status == "in_progress":
        ta.started_at = ta.started_at or datetime.datetime.utcnow()
        if ta.task.status == "pending":
            ta.task.status = "in_progress"
    elif data.status == "completed":
        ta.completed_at = datetime.datetime.utcnow()
        ta.completion_note = data.completion_note
        # If all assignees completed, mark task completed for org verification
        all_done = all(other.status in ("completed", "verified") for other in ta.task.assignments)
        if all_done:
            ta.task.status = "completed"

    db.commit()
    return {"message": f"Task marked as '{ta.status}'.", "status": ta.status}


# -------------------------------------------------------------
# COMPLETE MISSION ENDPOINT (TASK 10.7)
# -------------------------------------------------------------

@router.post("/api/missions/{mission_id}/complete")
def complete_mission(
    mission_id: int,
    data: Optional[schemas.MissionCompleteSchema] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mission = _get_org_mission(mission_id, current_user, db)
    validate_mission_completion(db, mission)

    mission.status = "completed"
    mission.completed_at = datetime.datetime.utcnow()
    mission.completion_notes = data.completion_notes if data else None

    # Task 12: Idempotently generate verified volunteer experience & achievements
    generate_verified_experience_for_mission(db, mission)

    for role in mission.roles:
        for app in role.applications:
            if app.status == "confirmed" and app.volunteer and app.volunteer.user_id:
                create_notification(
                    db=db,
                    recipient_user_id=app.volunteer.user_id,
                    notification_type="mission_completed",
                    title="Mission Completed & Feedback Available",
                    message=f"'{mission.title}' is complete! Your verified experience is updated and post-mission feedback is now open.",
                    related_mission_id=mission.id,
                    related_assignment_id=app.id,
                    action_url="/volunteer/feedback",
                    event_key=f"m_done_{mission.id}_{app.volunteer.user_id}",
                )

    if mission.organisation and mission.organisation.user_id:
        create_notification(
            db=db,
            recipient_user_id=mission.organisation.user_id,
            notification_type="feedback_available",
            title="Submit Volunteer Feedback & Impact Report",
            message=f"'{mission.title}' is complete. You can now evaluate participating volunteers and submit the mission impact report.",
            related_mission_id=mission.id,
            action_url="/org/feedback",
            event_key=f"org_fb_avail_{mission.id}",
        )

    db.commit()
    return {
        "message": f"Mission '{mission.title}' marked as completed!",
        "status": mission.status,
        "completed_at": mission.completed_at,
    }
