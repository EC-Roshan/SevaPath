import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from auth import get_current_user
from models import (
    User,
    VolunteerProfile,
    Mission,
    MissionRole,
    Application,
    TrainingModule,
    TrainingAssignment,
    TrainingProgress,
    MentoringSession,
)
import schemas
from notification_service import create_notification
from readiness_service import compute_assignment_readiness

router = APIRouter(tags=["Training & Mentoring"])


def _get_org_or_403(current_user: User):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    return current_user.organisation_profile


def _get_vol_or_403(current_user: User):
    if current_user.role != "volunteer" or not current_user.volunteer_profile:
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    return current_user.volunteer_profile


def _serialize_module(m: TrainingModule):
    return {
        "id": m.id,
        "org_id": m.org_id,
        "mission_id": m.mission_id,
        "mission_title": m.mission.title if m.mission else None,
        "mission_role_id": m.mission_role_id,
        "role_name": m.role.role_name if m.role else None,
        "title": m.title,
        "description": m.description,
        "estimated_minutes": m.estimated_minutes,
        "is_required": m.is_required,
        "instructions": m.instructions,
        "checklist_steps": m.checklist_steps or [],
        "safety_guidelines": m.safety_guidelines,
        "preparation_guidelines": m.preparation_guidelines,
        "resource_links": m.resource_links or [],
        "knowledge_check": m.knowledge_check or [],
        "created_at": m.created_at,
    }


# -------------------------------------------------------------
# ORGANISATION TRAINING MANAGER
# -------------------------------------------------------------

@router.get("/api/organisation/training-modules")
def list_org_training_modules(
    mission_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_or_403(current_user)
    query = db.query(TrainingModule).filter(TrainingModule.org_id == org.id)
    if mission_id:
        query = query.filter(TrainingModule.mission_id == mission_id)
    modules = query.order_by(TrainingModule.id.desc()).all()
    results = []
    for m in modules:
        item = _serialize_module(m)
        assignments = []
        for a in m.assignments:
            prog = a.progress
            assignments.append({
                "assignment_id": a.id,
                "volunteer_id": a.volunteer_id,
                "volunteer_name": a.volunteer.name if a.volunteer else "Volunteer",
                "status": prog.status if prog else "not_started",
                "quiz_score": prog.quiz_score if prog else None,
                "org_verified": bool(prog.org_verified) if prog else False,
                "completed_at": prog.completed_at if prog else None,
            })
        item["assignments"] = assignments
        results.append(item)
    return results


@router.post("/api/organisation/training-modules")
def create_training_module(
    data: schemas.TrainingModuleCreateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_or_403(current_user)
    if data.mission_id:
        m = db.query(Mission).filter(Mission.id == data.mission_id, Mission.org_id == org.id).first()
        if not m:
            raise HTTPException(status_code=404, detail="Mission not found for this organisation.")
    if data.mission_role_id:
        r = db.query(MissionRole).filter(MissionRole.id == data.mission_role_id).first()
        if not r or r.mission.org_id != org.id:
            raise HTTPException(status_code=404, detail="Mission role not found.")

    module = TrainingModule(
        org_id=org.id,
        mission_id=data.mission_id,
        mission_role_id=data.mission_role_id,
        title=data.title.strip(),
        description=data.description.strip(),
        estimated_minutes=max(1, data.estimated_minutes),
        is_required=data.is_required,
        instructions=data.instructions.strip(),
        checklist_steps=data.checklist_steps,
        safety_guidelines=data.safety_guidelines,
        preparation_guidelines=data.preparation_guidelines,
        resource_links=data.resource_links,
        knowledge_check=[q.model_dump() for q in data.knowledge_check],
    )
    db.add(module)
    db.commit()
    db.refresh(module)
    return _serialize_module(module)


@router.put("/api/organisation/training-modules/{module_id}")
def update_training_module(
    module_id: int,
    data: schemas.TrainingModuleCreateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_or_403(current_user)
    module = db.query(TrainingModule).filter(TrainingModule.id == module_id, TrainingModule.org_id == org.id).first()
    if not module:
        raise HTTPException(status_code=404, detail="Training module not found.")

    module.mission_id = data.mission_id
    module.mission_role_id = data.mission_role_id
    module.title = data.title.strip()
    module.description = data.description.strip()
    module.estimated_minutes = max(1, data.estimated_minutes)
    module.is_required = data.is_required
    module.instructions = data.instructions.strip()
    module.checklist_steps = data.checklist_steps
    module.safety_guidelines = data.safety_guidelines
    module.preparation_guidelines = data.preparation_guidelines
    module.resource_links = data.resource_links
    module.knowledge_check = [q.model_dump() for q in data.knowledge_check]
    db.commit()
    db.refresh(module)
    return _serialize_module(module)


@router.post("/api/organisation/training-modules/{module_id}/assign")
def assign_training_to_volunteers(
    module_id: int,
    data: schemas.TrainingAssignSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_or_403(current_user)
    module = db.query(TrainingModule).filter(TrainingModule.id == module_id, TrainingModule.org_id == org.id).first()
    if not module:
        raise HTTPException(status_code=404, detail="Training module not found.")

    target_mission_id = data.mission_id or module.mission_id
    target_role_id = data.mission_role_id or module.mission_role_id
    assigned_count = 0

    for vol_id in data.volunteer_ids:
        vol = db.query(VolunteerProfile).filter(VolunteerProfile.id == vol_id).first()
        if not vol:
            continue
        existing = (
            db.query(TrainingAssignment)
            .filter(
                TrainingAssignment.module_id == module.id,
                TrainingAssignment.volunteer_id == vol.id,
                TrainingAssignment.mission_id == target_mission_id,
            )
            .first()
        )
        if existing:
            continue

        ta = TrainingAssignment(
            module_id=module.id,
            volunteer_id=vol.id,
            mission_id=target_mission_id,
            mission_role_id=target_role_id,
            assigned_by=current_user.id,
        )
        db.add(ta)
        db.flush()

        prog = TrainingProgress(
            assignment_id=ta.id,
            volunteer_id=vol.id,
            status="not_started",
            completed_steps=[],
        )
        db.add(prog)
        assigned_count += 1

        if vol.user_id:
            create_notification(
                db=db,
                recipient_user_id=vol.user_id,
                notification_type="training_assigned",
                title="New Training Module Assigned",
                message=f"'{module.title}' ({'Required' if module.is_required else 'Optional'}) has been assigned for your preparation.",
                related_mission_id=target_mission_id,
                action_url="/volunteer/training",
                event_key=f"training_assigned_{ta.id}_{vol.id}",
            )

    db.commit()
    return {"message": f"Assigned '{module.title}' to {assigned_count} volunteer(s).", "assigned_count": assigned_count}


@router.patch("/api/organisation/training-progress/{assignment_id}/verify")
def verify_volunteer_training_readiness(
    assignment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_or_403(current_user)
    ta = db.query(TrainingAssignment).filter(TrainingAssignment.id == assignment_id).first()
    if not ta or not ta.module or ta.module.org_id != org.id:
        raise HTTPException(status_code=404, detail="Training assignment not found.")
    if not ta.progress:
        raise HTTPException(status_code=400, detail="Training progress record missing.")
    if ta.progress.status != "completed":
        raise HTTPException(status_code=400, detail="Volunteer must complete training before verification.")

    ta.progress.org_verified = True
    db.commit()
    return {"message": "Volunteer training readiness verified.", "org_verified": True}


# -------------------------------------------------------------
# VOLUNTEER TRAINING CENTRE
# -------------------------------------------------------------

@router.get("/api/volunteer/training")
def get_my_training_centre(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol_or_403(current_user)
    assignments = (
        db.query(TrainingAssignment)
        .filter(TrainingAssignment.volunteer_id == vol.id)
        .order_by(TrainingAssignment.assigned_at.desc())
        .all()
    )

    items = []
    for a in assignments:
        m = a.module
        prog = a.progress
        mentoring = None
        if a.mission_id:
            mentoring = (
                db.query(MentoringSession)
                .filter(
                    MentoringSession.mission_id == a.mission_id,
                    MentoringSession.beginner_volunteer_id == vol.id,
                )
                .first()
            )
        items.append({
            "assignment_id": a.id,
            "module_id": m.id,
            "title": m.title,
            "description": m.description,
            "estimated_minutes": m.estimated_minutes,
            "is_required": m.is_required,
            "instructions": m.instructions,
            "checklist_steps": m.checklist_steps or [],
            "safety_guidelines": m.safety_guidelines,
            "preparation_guidelines": m.preparation_guidelines,
            "resource_links": m.resource_links or [],
            "knowledge_check": m.knowledge_check or [],
            "mission_id": a.mission_id,
            "mission_title": a.mission.title if a.mission else "General Preparation",
            "role_name": a.role.role_name if a.role else "Mission Volunteer",
            "status": prog.status if prog else "not_started",
            "completed_steps": prog.completed_steps if prog else [],
            "quiz_score": prog.quiz_score if prog else None,
            "quiz_passed": prog.quiz_passed if prog else False,
            "org_verified": prog.org_verified if prog else False,
            "mentor_name": mentoring.mentor.name if (mentoring and mentoring.mentor) else None,
            "mentoring_status": mentoring.status if mentoring else None,
        })
    return items


@router.patch("/api/volunteer/training/{assignment_id}/progress")
def update_my_training_progress(
    assignment_id: int,
    data: schemas.TrainingProgressUpdateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol_or_403(current_user)
    ta = (
        db.query(TrainingAssignment)
        .filter(TrainingAssignment.id == assignment_id, TrainingAssignment.volunteer_id == vol.id)
        .first()
    )
    if not ta:
        raise HTTPException(status_code=404, detail="Training assignment not found.")
    if data.status not in ("not_started", "in_progress", "completed"):
        raise HTTPException(status_code=400, detail="Invalid training status.")

    prog = ta.progress
    if not prog:
        prog = TrainingProgress(assignment_id=ta.id, volunteer_id=vol.id)
        db.add(prog)

    if data.completed_steps is not None:
        prog.completed_steps = data.completed_steps

    module = ta.module
    questions = module.knowledge_check or []
    if data.quiz_answers is not None and questions:
        correct = 0
        for idx, q in enumerate(questions):
            if idx < len(data.quiz_answers) and data.quiz_answers[idx] == q.get("correct_index", 0):
                correct += 1
        score_pct = round((correct / len(questions)) * 100.0, 1)
        prog.quiz_score = score_pct
        prog.quiz_passed = score_pct >= 50.0
    elif not questions:
        prog.quiz_passed = True

    if data.status == "in_progress" and not prog.started_at:
        prog.started_at = datetime.datetime.utcnow()
    if data.status == "completed":
        if questions and not prog.quiz_passed:
            raise HTTPException(
                status_code=400,
                detail="Please answer the knowledge check (at least 50% correct) before completing this module.",
            )
        prog.completed_at = datetime.datetime.utcnow()

        # Recompute readiness on linked mission application(s)
        if ta.mission_id:
            apps = (
                db.query(Application)
                .join(MissionRole)
                .filter(MissionRole.mission_id == ta.mission_id, Application.volunteer_id == vol.id)
                .all()
            )
            for app in apps:
                compute_assignment_readiness(db, app)

        # Notify organisation
        if module.organisation and module.organisation.user_id:
            create_notification(
                db=db,
                recipient_user_id=module.organisation.user_id,
                notification_type="training_completed",
                title="Volunteer Completed Training",
                message=f"{vol.name} completed training module '{module.title}'.",
                related_mission_id=ta.mission_id,
                event_key=f"training_done_{ta.id}_{vol.id}",
            )

    prog.status = data.status
    db.commit()
    return {
        "message": f"Training status updated to '{prog.status}'.",
        "status": prog.status,
        "quiz_score": prog.quiz_score,
        "quiz_passed": prog.quiz_passed,
    }


# -------------------------------------------------------------
# MENTOR ASSIGNMENT & MENTORING SESSIONS (TASK 6.4)
# -------------------------------------------------------------

@router.get("/api/missions/{mission_id}/mentoring")
def list_mission_mentoring(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_or_403(current_user)
    mission = db.query(Mission).filter(Mission.id == mission_id, Mission.org_id == org.id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")

    sessions = db.query(MentoringSession).filter(MentoringSession.mission_id == mission.id).all()
    return [
        {
            "id": s.id,
            "mission_id": s.mission_id,
            "mission_role_id": s.mission_role_id,
            "role_name": s.role.role_name if s.role else None,
            "mentor_volunteer_id": s.mentor_volunteer_id,
            "mentor_name": s.mentor.name if s.mentor else "Mentor",
            "beginner_volunteer_id": s.beginner_volunteer_id,
            "beginner_name": s.beginner.name if s.beginner else "Beginner",
            "status": s.status,
            "guidance_notes": s.guidance_notes,
            "beginner_confirmed": s.beginner_confirmed,
            "completed_at": s.completed_at,
        }
        for s in sessions
    ]


@router.post("/api/organisation/mentoring")
def assign_or_replace_mentor(
    data: schemas.MentorAssignSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_or_403(current_user)
    mission = db.query(Mission).filter(Mission.id == data.mission_id, Mission.org_id == org.id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if data.mentor_volunteer_id == data.beginner_volunteer_id:
        raise HTTPException(status_code=400, detail="A volunteer cannot mentor themselves.")

    mentor = db.query(VolunteerProfile).filter(VolunteerProfile.id == data.mentor_volunteer_id).first()
    beginner = db.query(VolunteerProfile).filter(VolunteerProfile.id == data.beginner_volunteer_id).first()
    if not mentor or not beginner:
        raise HTTPException(status_code=404, detail="Mentor or beginner volunteer not found.")

    session = (
        db.query(MentoringSession)
        .filter(
            MentoringSession.mission_id == mission.id,
            MentoringSession.beginner_volunteer_id == beginner.id,
        )
        .first()
    )
    if session:
        session.mentor_volunteer_id = mentor.id
        session.mission_role_id = data.mission_role_id or session.mission_role_id
    else:
        session = MentoringSession(
            mission_id=mission.id,
            mission_role_id=data.mission_role_id,
            mentor_volunteer_id=mentor.id,
            beginner_volunteer_id=beginner.id,
            status="assigned",
        )
        db.add(session)

    # Also sync mentor_volunteer_id on any matching Application
    apps = (
        db.query(Application)
        .join(MissionRole)
        .filter(MissionRole.mission_id == mission.id, Application.volunteer_id == beginner.id)
        .all()
    )
    for app in apps:
        app.mentor_volunteer_id = mentor.id

    db.flush()
    if beginner.user_id:
        create_notification(
            db=db,
            recipient_user_id=beginner.user_id,
            notification_type="mentor_assigned",
            title="Mentor Assigned for Mission",
            message=f"{mentor.name} has been assigned as your mentor for '{mission.title}'.",
            related_mission_id=mission.id,
            action_url="/volunteer/mentor",
            event_key=f"mentor_beg_{mission.id}_{beginner.id}_{mentor.id}",
        )
    if mentor.user_id:
        create_notification(
            db=db,
            recipient_user_id=mentor.user_id,
            notification_type="mentor_assigned",
            title="Beginner Assigned to You for Mentoring",
            message=f"You have been paired to mentor {beginner.name} for '{mission.title}'.",
            related_mission_id=mission.id,
            action_url="/volunteer/mentor",
            event_key=f"mentor_men_{mission.id}_{beginner.id}_{mentor.id}",
        )

    db.commit()
    return {"message": f"Assigned {mentor.name} as mentor for {beginner.name}.", "session_id": session.id}


@router.get("/api/volunteer/mentoring")
def get_my_mentoring(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol_or_403(current_user)
    as_beginner = db.query(MentoringSession).filter(MentoringSession.beginner_volunteer_id == vol.id).all()
    as_mentor = db.query(MentoringSession).filter(MentoringSession.mentor_volunteer_id == vol.id).all()

    def _ser(s: MentoringSession):
        return {
            "id": s.id,
            "mission_id": s.mission_id,
            "mission_title": s.mission.title if s.mission else "",
            "mission_date": s.mission.date if s.mission else "",
            "mission_time_slot": s.mission.time_slot if s.mission else "",
            "role_name": s.role.role_name if s.role else "Mission Role",
            "mentor_volunteer_id": s.mentor_volunteer_id,
            "mentor_name": s.mentor.name if s.mentor else "",
            "mentor_experience": s.mentor.experience_level if s.mentor else "",
            "beginner_volunteer_id": s.beginner_volunteer_id,
            "beginner_name": s.beginner.name if s.beginner else "",
            "status": s.status,
            "guidance_notes": s.guidance_notes or "",
            "beginner_confirmed": s.beginner_confirmed,
            "completed_at": s.completed_at,
        }

    return {
        "as_beginner": [_ser(s) for s in as_beginner],
        "as_mentor": [_ser(s) for s in as_mentor],
    }


@router.patch("/api/volunteer/mentoring/{session_id}")
def update_mentoring_session(
    session_id: int,
    data: schemas.MentoringUpdateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vol = _get_vol_or_403(current_user)
    session = db.query(MentoringSession).filter(MentoringSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Mentoring session not found.")

    is_mentor = session.mentor_volunteer_id == vol.id
    is_beginner = session.beginner_volunteer_id == vol.id
    if not (is_mentor or is_beginner):
        raise HTTPException(status_code=403, detail="Not authorized to update this mentoring session.")

    if is_mentor:
        if data.guidance_notes is not None:
            session.guidance_notes = data.guidance_notes
        if data.status in ("assigned", "in_progress", "completed"):
            session.status = data.status
            if data.status == "completed":
                session.completed_at = datetime.datetime.utcnow()

    if is_beginner and data.beginner_confirmed is not None:
        session.beginner_confirmed = data.beginner_confirmed
        if data.beginner_confirmed and session.status == "assigned":
            session.status = "in_progress"

    # Recompute readiness for the beginner on this mission
    apps = (
        db.query(Application)
        .join(MissionRole)
        .filter(
            MissionRole.mission_id == session.mission_id,
            Application.volunteer_id == session.beginner_volunteer_id,
        )
        .all()
    )
    for app in apps:
        compute_assignment_readiness(db, app)

    db.commit()
    return {"message": "Mentoring session updated.", "status": session.status}


@router.get("/api/organisation/missions/{mission_id}/readiness")
def get_mission_volunteer_readiness(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_or_403(current_user)
    mission = db.query(Mission).filter(Mission.id == mission_id, Mission.org_id == org.id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")

    items = []
    for role in mission.roles:
        for app in role.applications:
            if app.status in ("not_selected", "declined", "cancelled"):
                continue
            r_info = compute_assignment_readiness(db, app)
            items.append({
                "application_id": app.id,
                "volunteer_id": app.volunteer_id,
                "volunteer_name": app.volunteer.name if app.volunteer else "Volunteer",
                "experience_level": app.volunteer.experience_level if app.volunteer else "beginner",
                "role_id": role.id,
                "role_name": role.role_name,
                "assignment_type": app.assignment_type or ("backup" if app.status in ("selected_backup", "standby") else "primary"),
                "status": app.status,
                **r_info,
            })
    db.commit()
    return {"mission_id": mission.id, "volunteers": items}
