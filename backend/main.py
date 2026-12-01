import os
import datetime
from typing import List, Optional, Dict, Any
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from database import engine, Base, get_db
import models
from models import User, VolunteerProfile, OrganisationProfile, Mission, MissionRole, Application
import schemas
from auth import (
    get_password_hash,
    verify_password,
    create_access_token,
    get_current_user
)
from matching import calculate_match_score
from gemini_service import parse_mission_text_with_gemini, generate_match_explanation
from config import PORT
from migrations import run_non_destructive_migrations
from validators import (
    ALLOWED_STATUS_TRANSITIONS,
    ACTIVE_RECRUITING_STATUSES,
    parse_iso_date,
    validate_mission_dates_and_times,
    validate_mission_open_for_applications,
    check_volunteer_schedule_conflict,
)
from routers import admin as admin_router
from routers import verification as verification_router
from routers import team_composer as team_composer_router
from routers import training as training_router
from routers import assignments as assignments_router
from routers import notifications as notifications_router
from routers import execution as execution_router
from routers import feedback as feedback_router
from routers import growth as growth_router
from routers import impact as impact_router
from sms_service import normalize_e164_phone
from notification_service import create_notification
from readiness_service import check_mission_ready_for_execution
from routers.execution import validate_mission_completion
from growth_service import generate_verified_experience_for_mission
from reliability_service import (
    calculate_volunteer_reliability,
    apply_reliability_ranking,
    get_volunteer_verified_evidence,
)
from gemini_service import generate_match_explanation_with_meta

# Run non-destructive schema migrations and ensure dev admin exists
run_non_destructive_migrations()

# Auto-seed database if empty (ensures demo data on fresh Vercel / Cloud deployments)
try:
    from database import SessionLocal
    with SessionLocal() as init_db:
        if init_db.query(VolunteerProfile).count() == 0:
            print("[SevaPath] No volunteer data detected. Auto-seeding initial community data...")
            from seed import seed_database
            seed_database(drop_existing=False)
except Exception as e:
    print(f"[SevaPath] Database startup auto-seed check: {e}")

app = FastAPI(
    title="SevaPath API",
    description="Community Volunteer Matching Platform with Explainable AI",
    version="1.1.0"
)

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin_router.router)
app.include_router(verification_router.router)
app.include_router(team_composer_router.router)
app.include_router(training_router.router)
app.include_router(assignments_router.router)
app.include_router(notifications_router.router)
app.include_router(execution_router.router)
app.include_router(feedback_router.router)
app.include_router(growth_router.router)
app.include_router(impact_router.router)


def get_user_profile_dict(user: User) -> Dict[str, Any]:
    if user.role == "admin":
        return {
            "name": user.full_name or "SevaPath Administrator",
            "is_active": bool(getattr(user, "is_active", True)),
        }
    if user.role == "volunteer" and user.volunteer_profile:
        vp = user.volunteer_profile
        return {
            "id": vp.id,
            "name": vp.name,
            "age": vp.age,
            "contact": vp.contact,
            "interests": vp.interests or [],
            "skills": vp.skills or [],
            "experience_level": vp.experience_level,
            "availability": vp.availability or {"days": [], "hours": []},
            "location_lat": vp.location_lat,
            "location_lng": vp.location_lng,
            "neighbourhood_name": vp.neighbourhood_name,
            "max_distance_km": vp.max_distance_km,
            "willingness_to_learn": vp.willingness_to_learn,
        }
    elif user.role == "organisation" and user.organisation_profile:
        op = user.organisation_profile
        return {
            "id": op.id,
            "org_name": op.org_name,
            "contact": op.contact,
            "location_city": op.location_city,
            "description": op.description,
            "verification_status": op.verification_status,
            "rejection_reason": op.rejection_reason,
            "darpan_id": op.darpan_id,
            "registration_number": op.registration_number,
        }
    return {}


# -------------------------------------------------------------
# AUTH ENDPOINTS
# -------------------------------------------------------------

@app.post("/api/auth/signup", response_model=schemas.TokenResponse)
def signup(data: schemas.UserSignup, db: Session = Depends(get_db)):
    # Check existing user
    existing_user = db.query(User).filter(User.email == data.email.lower()).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    if data.role not in ["volunteer", "organisation"]:
        raise HTTPException(status_code=400, detail="Role must be either 'volunteer' or 'organisation'.")

    hashed_pw = get_password_hash(data.password)
    user = User(
        email=data.email.lower(),
        hashed_password=hashed_pw,
        role=data.role
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Initialize profile with user-provided onboarding data
    if data.role == "volunteer":
        v_name = data.name.strip() if data.name else data.email.split("@")[0].capitalize()
        profile = VolunteerProfile(
            user_id=user.id,
            name=v_name,
            age=data.age or 22,
            contact=data.contact or data.email,
            interests=data.interests or ["Community Welfare"],
            skills=data.skills or ["Teamwork"],
            experience_level=data.experience_level or "beginner",
            availability=data.availability or {"days": ["Saturday", "Sunday"], "hours": ["Morning"]},
            location_lat=data.location_lat if data.location_lat is not None else 26.8467,
            location_lng=data.location_lng if data.location_lng is not None else 80.9462,
            neighbourhood_name=data.neighbourhood_name or "Hazratganj",
            max_distance_km=data.max_distance_km if data.max_distance_km is not None else 10.0,
            willingness_to_learn=data.willingness_to_learn if data.willingness_to_learn is not None else True
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    else:
        o_name = data.org_name.strip() if data.org_name else (data.name or "Community Organisation")
        profile = OrganisationProfile(
            user_id=user.id,
            org_name=o_name,
            contact=data.contact or data.email,
            location_city=data.location_city or "Lucknow",
            description=data.description or "Community action group dedicated to social impact"
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)

    access_token = create_access_token(data={"sub": str(user.id), "role": user.role})
    profile_dict = get_user_profile_dict(user)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "profile": profile_dict
        }
    }


@app.post("/api/auth/login", response_model=schemas.TokenResponse)
def login(data: schemas.UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.lower()).first()
    if not user or not verify_password(data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not getattr(user, "is_active", True):
        raise HTTPException(status_code=403, detail="Your account has been suspended by an administrator.")

    access_token = create_access_token(data={"sub": str(user.id), "role": user.role})
    profile_dict = get_user_profile_dict(user)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "profile": profile_dict
        }
    }


@app.get("/api/auth/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "email": current_user.email,
        "role": current_user.role,
        "profile": get_user_profile_dict(current_user)
    }


# -------------------------------------------------------------
# VOLUNTEER PROFILE ENDPOINTS (FEATURE 1)
# -------------------------------------------------------------

@app.get("/api/volunteer/profile", response_model=schemas.VolunteerProfileSchema)
def get_volunteer_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user.role != "volunteer":
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    profile = current_user.volunteer_profile
    if not profile:
        raise HTTPException(status_code=404, detail="Volunteer profile not found.")
    return profile


@app.put("/api/volunteer/profile", response_model=schemas.VolunteerProfileSchema)
def update_volunteer_profile(
    data: schemas.VolunteerProfileSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "volunteer":
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    profile = current_user.volunteer_profile
    if not profile:
        profile = VolunteerProfile(user_id=current_user.id)
        db.add(profile)

    profile.name = data.name
    profile.age = data.age
    profile.contact = data.contact
    profile.interests = data.interests
    profile.skills = data.skills
    profile.experience_level = data.experience_level
    profile.availability = data.availability
    profile.location_lat = data.location_lat
    profile.location_lng = data.location_lng
    profile.neighbourhood_name = data.neighbourhood_name
    profile.max_distance_km = data.max_distance_km
    profile.willingness_to_learn = data.willingness_to_learn
    if data.country_code is not None:
        profile.country_code = data.country_code
    if data.phone_e164 is not None or data.contact is not None:
        raw_p = data.phone_e164 or data.contact
        profile.phone_e164 = normalize_e164_phone(raw_p, profile.country_code or "+91")
    if data.sms_consent is not None:
        profile.sms_consent = bool(data.sms_consent)
    if data.sms_preferences is not None:
        profile.sms_preferences = data.sms_preferences

    db.commit()
    db.refresh(profile)
    return profile


# -------------------------------------------------------------
# ORGANISATION PROFILE ENDPOINTS
# -------------------------------------------------------------

@app.get("/api/organisation/profile", response_model=schemas.OrganisationProfileSchema)
def get_org_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user.role != "organisation":
        raise HTTPException(status_code=403, detail="Organisation access only.")
    profile = current_user.organisation_profile
    if not profile:
        raise HTTPException(status_code=404, detail="Organisation profile not found.")
    return profile


@app.put("/api/organisation/profile", response_model=schemas.OrganisationProfileSchema)
def update_org_profile(
    data: schemas.OrganisationProfileSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "organisation":
        raise HTTPException(status_code=403, detail="Organisation access only.")
    profile = current_user.organisation_profile
    if not profile:
        profile = OrganisationProfile(user_id=current_user.id)
        db.add(profile)

    profile.org_name = data.org_name
    profile.contact = data.contact
    profile.location_city = data.location_city
    profile.description = data.description

    db.commit()
    db.refresh(profile)
    return profile


# -------------------------------------------------------------
# AI MISSION BUILDER (FEATURE 2)
# -------------------------------------------------------------

@app.post("/api/missions/ai-parse")
def ai_parse_mission(
    request: schemas.ParseMissionRequest,
    current_user: User = Depends(get_current_user)
):
    if current_user.role != "organisation":
        raise HTTPException(status_code=403, detail="Only organisations can use the AI Mission Builder.")
    
    parsed_json = parse_mission_text_with_gemini(request.prompt)
    return parsed_json


# -------------------------------------------------------------
# MISSION MANAGEMENT & LIFECYCLE (TASK 4)
# -------------------------------------------------------------

def _serialize_mission(m: Mission) -> schemas.MissionResponseSchema:
    res = schemas.MissionResponseSchema.model_validate(m)
    res.org_name = m.organisation.org_name if m.organisation else "Community Partner"
    res.org_verification_status = m.organisation.verification_status if m.organisation else "not_submitted"
    return res


def _ensure_can_publish(org_profile: OrganisationProfile, mission_date: str, ai_generated: bool, ai_reviewed: bool):
    if org_profile.verification_status != "verified":
        raise HTTPException(
            status_code=403,
            detail="Only verified organisations can publish missions. Please complete NGO verification first (you may save as a draft)."
        )
    if ai_generated and not ai_reviewed:
        raise HTTPException(
            status_code=400,
            detail="Please review and confirm AI-generated dates, locations, and role requirements before publishing."
        )
    validate_mission_dates_and_times(mission_date, allow_past_date=False)


@app.post("/api/missions", response_model=schemas.MissionResponseSchema)
def create_mission(
    data: schemas.MissionCreateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "organisation":
        raise HTTPException(status_code=403, detail="Only organisations can create missions.")
    org_profile = current_user.organisation_profile
    if not org_profile:
        raise HTTPException(status_code=400, detail="Organisation profile missing.")
    if not data.roles or len(data.roles) == 0:
        raise HTTPException(status_code=400, detail="A mission must define at least one volunteer role.")
    for r in data.roles:
        if r.people_needed < 1:
            raise HTTPException(status_code=400, detail=f"Role '{r.role_name}' must require at least 1 volunteer.")

    validate_mission_dates_and_times(
        data.date,
        start_time=data.start_time,
        end_time=data.end_time,
        application_deadline=data.application_deadline,
        allow_past_date=False,
    )

    desired_status = (data.status or "draft").strip().lower()
    if desired_status not in ("draft", "published", "recruiting"):
        raise HTTPException(status_code=400, detail="Initial mission status must be 'draft', 'published', or 'recruiting'.")

    ai_generated = bool(data.ai_generated)
    ai_reviewed = bool(data.ai_reviewed)
    if desired_status in ("published", "recruiting"):
        _ensure_can_publish(org_profile, data.date, ai_generated, ai_reviewed)

    time_slot_str = data.time_slot
    if data.start_time and data.end_time and data.start_time not in time_slot_str:
        time_slot_str = f"{data.time_slot} ({data.start_time} - {data.end_time})"

    mission = Mission(
        org_id=org_profile.id,
        title=data.title.strip(),
        description=data.description,
        cause=data.cause.strip(),
        date=data.date.strip(),
        time_slot=time_slot_str,
        start_time=data.start_time,
        end_time=data.end_time,
        application_deadline=data.application_deadline,
        location_lat=data.location_lat,
        location_lng=data.location_lng,
        neighbourhood_name=data.neighbourhood_name.strip(),
        city=data.city.strip(),
        status=desired_status,
        ai_generated=ai_generated,
        ai_reviewed=ai_reviewed,
    )
    db.add(mission)
    db.commit()
    db.refresh(mission)

    for role_data in data.roles:
        m_role = MissionRole(
            mission_id=mission.id,
            role_name=role_data.role_name.strip(),
            required_skills=role_data.required_skills,
            qualifications=role_data.qualifications,
            responsibilities=role_data.responsibilities,
            people_needed=role_data.people_needed,
            beginner_friendly=role_data.beginner_friendly
        )
        db.add(m_role)
    db.commit()
    db.refresh(mission)

    return _serialize_mission(mission)


@app.put("/api/missions/{mission_id}", response_model=schemas.MissionResponseSchema)
def update_mission(
    mission_id: int,
    data: schemas.MissionUpdateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized to edit this mission.")
    if mission.status in ("completed", "cancelled"):
        raise HTTPException(status_code=400, detail=f"Cannot edit a '{mission.status}' mission.")

    new_date = data.date if data.date is not None else mission.date
    new_start = data.start_time if data.start_time is not None else mission.start_time
    new_end = data.end_time if data.end_time is not None else mission.end_time
    new_deadline = data.application_deadline if data.application_deadline is not None else mission.application_deadline
    validate_mission_dates_and_times(new_date, new_start, new_end, new_deadline, allow_past_date=False)

    # Check if confirmed volunteers exist (selected_primary / selected_backup)
    selected_apps = []
    for r in mission.roles:
        for a in r.applications:
            if a.status in ("selected_primary", "selected_backup"):
                selected_apps.append(a)

    schedule_or_location_changed = (
        (data.date is not None and data.date != mission.date)
        or (data.time_slot is not None and data.time_slot != mission.time_slot)
        or (data.start_time is not None and data.start_time != mission.start_time)
        or (data.end_time is not None and data.end_time != mission.end_time)
        or (data.neighbourhood_name is not None and data.neighbourhood_name != mission.neighbourhood_name)
    )

    if selected_apps and schedule_or_location_changed and not data.confirm_volunteer_reconfirmation:
        raise HTTPException(
            status_code=409,
            detail="Confirmed volunteers are already assigned to this mission. Confirm volunteer reconfirmation to proceed with schedule or location edits."
        )

    if data.roles is not None:
        if len(data.roles) == 0:
            raise HTTPException(status_code=400, detail="Mission must have at least one role.")
        existing_role_map = {r.id: r for r in mission.roles}
        incoming_ids = {r.id for r in data.roles if r.id}

        # Protect against removing roles or shrinking headcount below selected primary volunteers
        for old_role in mission.roles:
            selected_primary_cnt = sum(1 for a in old_role.applications if a.status == "selected_primary")
            if old_role.id not in incoming_ids and selected_primary_cnt > 0:
                raise HTTPException(
                    status_code=409,
                    detail=f"Cannot remove role '{old_role.role_name}' because {selected_primary_cnt} primary volunteer(s) are already assigned."
                )

        for r_in in data.roles:
            if r_in.people_needed < 1:
                raise HTTPException(status_code=400, detail=f"Role '{r_in.role_name}' must require at least 1 volunteer.")
            if r_in.id and r_in.id in existing_role_map:
                old_role = existing_role_map[r_in.id]
                selected_primary_cnt = sum(1 for a in old_role.applications if a.status == "selected_primary")
                if r_in.people_needed < selected_primary_cnt:
                    raise HTTPException(
                        status_code=409,
                        detail=f"Cannot reduce '{old_role.role_name}' headcount below {selected_primary_cnt} already-selected primary volunteer(s)."
                    )
                old_role.role_name = r_in.role_name.strip()
                old_role.required_skills = r_in.required_skills
                old_role.qualifications = r_in.qualifications
                old_role.responsibilities = r_in.responsibilities
                old_role.people_needed = r_in.people_needed
                old_role.beginner_friendly = r_in.beginner_friendly
            else:
                db.add(MissionRole(
                    mission_id=mission.id,
                    role_name=r_in.role_name.strip(),
                    required_skills=r_in.required_skills,
                    qualifications=r_in.qualifications,
                    responsibilities=r_in.responsibilities,
                    people_needed=r_in.people_needed,
                    beginner_friendly=r_in.beginner_friendly,
                ))

        for old_role in list(mission.roles):
            if old_role.id not in incoming_ids:
                db.delete(old_role)

    if data.title is not None:
        mission.title = data.title.strip()
    if data.description is not None:
        mission.description = data.description
    if data.cause is not None:
        mission.cause = data.cause.strip()
    if data.date is not None:
        mission.date = data.date.strip()
    if data.time_slot is not None:
        mission.time_slot = data.time_slot
    if data.start_time is not None:
        mission.start_time = data.start_time
    if data.end_time is not None:
        mission.end_time = data.end_time
    if data.application_deadline is not None:
        mission.application_deadline = data.application_deadline
    if data.location_lat is not None:
        mission.location_lat = data.location_lat
    if data.location_lng is not None:
        mission.location_lng = data.location_lng
    if data.neighbourhood_name is not None:
        mission.neighbourhood_name = data.neighbourhood_name.strip()
    if data.city is not None:
        mission.city = data.city.strip()
    if data.ai_reviewed is not None:
        mission.ai_reviewed = data.ai_reviewed

    if selected_apps and schedule_or_location_changed and data.confirm_volunteer_reconfirmation:
        mission.needs_reconfirmation = True

    db.commit()
    db.refresh(mission)
    return _serialize_mission(mission)


@app.post("/api/missions/{mission_id}/publish", response_model=schemas.MissionResponseSchema)
def publish_mission(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized to publish this mission.")
    if mission.status != "draft":
        raise HTTPException(status_code=400, detail=f"Only draft missions can be published (current: {mission.status}).")

    _ensure_can_publish(
        current_user.organisation_profile,
        mission.date,
        mission.ai_generated,
        mission.ai_reviewed,
    )
    mission.status = "recruiting"
    db.commit()
    db.refresh(mission)
    return _serialize_mission(mission)


@app.patch("/api/missions/{mission_id}/status", response_model=schemas.MissionResponseSchema)
def transition_mission_status(
    mission_id: int,
    data: schemas.MissionStatusTransitionSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized to update this mission.")

    target_status = data.status.strip().lower()
    allowed = ALLOWED_STATUS_TRANSITIONS.get(mission.status, set())
    if target_status not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status transition from '{mission.status}' to '{target_status}'. Allowed: {sorted(allowed)}"
        )

    if target_status in ("published", "recruiting") and mission.status == "draft":
        _ensure_can_publish(
            current_user.organisation_profile,
            mission.date,
            mission.ai_generated,
            mission.ai_reviewed,
        )

    if target_status == "ready":
        is_ready, ready_msg = check_mission_ready_for_execution(db, mission)
        if not is_ready:
            raise HTTPException(status_code=400, detail=ready_msg)

    if target_status == "completed":
        validate_mission_completion(db, mission)
        mission.completed_at = datetime.datetime.utcnow()

    if target_status == "cancelled":
        mission.cancellation_reason = data.reason
        for r in mission.roles:
            for a in r.applications:
                if a.status in ("confirmed", "awaiting_confirmation", "standby", "replacement_offered", "selected_primary", "selected_backup"):
                    if a.volunteer and a.volunteer.user_id:
                        create_notification(
                            db=db,
                            recipient_user_id=a.volunteer.user_id,
                            notification_type="mission_cancelled",
                            title="Mission Cancelled",
                            message=f"'{mission.title}' scheduled for {mission.date} has been cancelled. Reason: {data.reason or 'Not specified'}",
                            related_mission_id=mission.id,
                            related_assignment_id=a.id,
                            action_url="/volunteer/my-missions",
                            event_key=f"m_cancel_{mission.id}_{a.volunteer.user_id}",
                            send_sms=True,
                            sms_message=f"SevaPath: '{mission.title}' on {mission.date} has been cancelled. Check your dashboard for details.",
                        )

    mission.status = target_status
    if target_status == "completed":
        generate_verified_experience_for_mission(db, mission)
    db.commit()
    db.refresh(mission)
    return _serialize_mission(mission)


@app.patch("/api/missions/{mission_id}/reschedule", response_model=schemas.MissionResponseSchema)
def reschedule_mission(
    mission_id: int,
    data: schemas.MissionRescheduleSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized to reschedule this mission.")
    if mission.status in ("completed", "cancelled"):
        raise HTTPException(status_code=400, detail=f"Cannot reschedule a '{mission.status}' mission.")

    validate_mission_dates_and_times(
        data.date,
        data.start_time,
        data.end_time,
        data.application_deadline,
        allow_past_date=False,
    )

    has_selected = any(
        a.status in ("selected_primary", "selected_backup", "confirmed", "standby", "awaiting_confirmation")
        for r in mission.roles
        for a in r.applications
    )
    if has_selected and not data.confirm_volunteer_reconfirmation:
        raise HTTPException(
            status_code=409,
            detail="This mission has selected/confirmed volunteers. Confirm volunteer reconfirmation to reschedule."
        )

    mission.date = data.date.strip()
    mission.time_slot = data.time_slot
    mission.start_time = data.start_time
    mission.end_time = data.end_time
    if data.application_deadline is not None:
        mission.application_deadline = data.application_deadline
    if has_selected:
        mission.needs_reconfirmation = True
        for r in mission.roles:
            for a in r.applications:
                if a.status in ("confirmed", "standby", "selected_primary", "selected_backup", "awaiting_confirmation"):
                    a.needs_reconfirmation = True
                    a.readiness_status = "pending"
                    if a.volunteer and a.volunteer.user_id:
                        create_notification(
                            db=db,
                            recipient_user_id=a.volunteer.user_id,
                            notification_type="mission_rescheduled",
                            title="Mission Rescheduled — Reconfirmation Required",
                            message=f"'{mission.title}' has been rescheduled to {mission.date} ({mission.time_slot}). Please review and reconfirm in My Missions.",
                            related_mission_id=mission.id,
                            related_assignment_id=a.id,
                            action_url="/volunteer/my-missions",
                            event_key=f"m_resched_{mission.id}_{a.id}_{mission.date}_{mission.time_slot}",
                            send_sms=True,
                            sms_message=f"SevaPath: '{mission.title}' has been rescheduled to {mission.date}. Please open your dashboard to reconfirm.",
                        )

    db.commit()
    db.refresh(mission)
    return _serialize_mission(mission)


@app.post("/api/missions/{mission_id}/cancel", response_model=schemas.MissionResponseSchema)
def cancel_mission(
    mission_id: int,
    data: Optional[schemas.MissionStatusTransitionSchema] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized to cancel this mission.")
    if mission.status in ("completed", "cancelled"):
        raise HTTPException(status_code=400, detail=f"Mission is already '{mission.status}'.")

    mission.status = "cancelled"
    mission.cancellation_reason = data.reason if data else None
    for r in mission.roles:
        for a in r.applications:
            if a.status in ("confirmed", "awaiting_confirmation", "standby", "replacement_offered", "selected_primary", "selected_backup"):
                if a.volunteer and a.volunteer.user_id:
                    create_notification(
                        db=db,
                        recipient_user_id=a.volunteer.user_id,
                        notification_type="mission_cancelled",
                        title="Mission Cancelled",
                        message=f"'{mission.title}' scheduled for {mission.date} has been cancelled.",
                        related_mission_id=mission.id,
                        related_assignment_id=a.id,
                        action_url="/volunteer/my-missions",
                        event_key=f"m_cancel_{mission.id}_{a.volunteer.user_id}",
                        send_sms=True,
                        sms_message=f"SevaPath: '{mission.title}' on {mission.date} has been cancelled. Check your dashboard for details.",
                    )
    db.commit()
    db.refresh(mission)
    return _serialize_mission(mission)


@app.get("/api/missions", response_model=List[schemas.MissionResponseSchema])
def list_missions(org_only: bool = False, current_user: Optional[User] = Depends(get_current_user), db: Session = Depends(get_db)):
    query = db.query(Mission)
    if org_only:
        if current_user.role != "organisation" or not current_user.organisation_profile:
            return []
        query = query.filter(Mission.org_id == current_user.organisation_profile.id)

    missions = query.order_by(Mission.id.desc()).all()
    return [_serialize_mission(m) for m in missions]


@app.get("/api/missions/{mission_id}", response_model=schemas.MissionResponseSchema)
def get_mission_detail(mission_id: int, db: Session = Depends(get_db)):
    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    return _serialize_mission(mission)


# -------------------------------------------------------------
# VOLUNTEER RECOMMENDATIONS & EXPLAINABLE MATCHES (FEATURES 3 & 4)
# -------------------------------------------------------------

@app.get("/api/volunteer/recommendations", response_model=List[schemas.MatchRecommendationSchema])
def get_recommendations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "volunteer":
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    profile = current_user.volunteer_profile
    if not profile:
        raise HTTPException(status_code=400, detail="Please complete your profile first.")

    v_dict = {
        "name": profile.name,
        "skills": profile.skills or [],
        "interests": profile.interests or [],
        "experience_level": profile.experience_level,
        "availability": profile.availability or {},
        "location_lat": profile.location_lat,
        "location_lng": profile.location_lng,
        "neighbourhood_name": profile.neighbourhood_name,
        "max_distance_km": profile.max_distance_km,
        "willingness_to_learn": profile.willingness_to_learn
    }

    existing_apps = {
        app.mission_role_id: app.status
        for app in db.query(Application).filter(Application.volunteer_id == profile.id).all()
    }

    today = datetime.date.today()
    missions = db.query(Mission).filter(Mission.status.in_(list(ACTIVE_RECRUITING_STATUSES))).all()
    recommendations = []
    vol_verified_ev = get_volunteer_verified_evidence(db, profile.id)
    vol_rel_info = calculate_volunteer_reliability(db, profile.id)

    for m in missions:
        # Exclude unverified/suspended organisations
        if not m.organisation or m.organisation.verification_status != "verified":
            continue
        if m.organisation.user and not getattr(m.organisation.user, "is_active", True):
            continue

        # Exclude past missions or expired application deadlines
        try:
            m_date = datetime.date.fromisoformat(str(m.date).strip())
            if m_date < today:
                continue
        except ValueError:
            continue

        if getattr(m, "application_deadline", None):
            try:
                dl_date = datetime.date.fromisoformat(str(m.application_deadline).strip())
                if today > dl_date:
                    continue
            except ValueError:
                pass

        m_dict = {
            "title": m.title,
            "cause": m.cause,
            "date": m.date,
            "time_slot": m.time_slot,
            "start_time": m.start_time,
            "end_time": m.end_time,
            "location_lat": m.location_lat,
            "location_lng": m.location_lng,
            "city": m.city,
            "neighbourhood_name": m.neighbourhood_name
        }
        for r in m.roles:
            r_dict = {
                "role_name": r.role_name,
                "required_skills": r.required_skills or [],
                "beginner_friendly": r.beginner_friendly
            }

            match_result = calculate_match_score(v_dict, m_dict, r_dict)
            if not match_result["is_eligible"]:
                continue

            exp_meta = generate_match_explanation_with_meta(
                v_dict, m_dict, r_dict, match_result,
                verified_evidence=vol_verified_ev,
                reliability_info=vol_rel_info,
            )
            status_val = existing_apps.get(r.id, None)

            recommendations.append({
                "mission_id": m.id,
                "mission_title": m.title,
                "mission_cause": m.cause,
                "mission_date": m.date,
                "mission_time_slot": m.time_slot,
                "neighbourhood_name": m.neighbourhood_name,
                "city": m.city,
                "org_name": m.organisation.org_name if m.organisation else "Community Org",
                "role_id": r.id,
                "role_name": r.role_name,
                "required_skills": r.required_skills or [],
                "beginner_friendly": r.beginner_friendly,
                "people_needed": r.people_needed,
                "match_score": match_result["total_score"],
                "distance_km": match_result["distance_km"],
                "is_eligible": match_result["is_eligible"],
                "breakdown": match_result["breakdown"],
                "why_fits_you": exp_meta["text"],
                "explanation_source": exp_meta["source"],
                "application_status": status_val,
                "mission_status": m.status,
                "org_verification_status": m.organisation.verification_status if m.organisation else "not_submitted",
                "verified_evidence": vol_verified_ev,
                "reliability": vol_rel_info,
            })

    recommendations.sort(key=lambda x: x["match_score"], reverse=True)
    return recommendations


# -------------------------------------------------------------
# APPLY AND SELECT (TASK 1 VALIDATED)
# -------------------------------------------------------------

def _build_vol_dict(profile: VolunteerProfile) -> Dict[str, Any]:
    return {
        "name": profile.name,
        "skills": profile.skills or [],
        "interests": profile.interests or [],
        "experience_level": profile.experience_level,
        "availability": profile.availability or {},
        "location_lat": profile.location_lat,
        "location_lng": profile.location_lng,
        "max_distance_km": profile.max_distance_km,
        "willingness_to_learn": profile.willingness_to_learn,
    }


def _build_mission_dict(m: Mission) -> Dict[str, Any]:
    return {
        "date": m.date,
        "time_slot": m.time_slot,
        "start_time": m.start_time,
        "end_time": m.end_time,
        "cause": m.cause,
        "location_lat": m.location_lat,
        "location_lng": m.location_lng,
    }


@app.post("/api/applications/apply")
def apply_to_role(
    data: schemas.ApplicationCreateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "volunteer":
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    profile = current_user.volunteer_profile
    if not profile:
        raise HTTPException(status_code=400, detail="Profile required.")

    role = db.query(MissionRole).filter(MissionRole.id == data.mission_role_id).first()
    if not role or not role.mission:
        raise HTTPException(status_code=404, detail="Mission role not found.")

    m = role.mission
    validate_mission_open_for_applications(m)

    # Validate eligibility before allowing application
    v_dict = _build_vol_dict(profile)
    m_dict = _build_mission_dict(m)
    r_dict = {
        "role_name": role.role_name,
        "required_skills": role.required_skills or [],
        "beginner_friendly": role.beginner_friendly,
    }
    match_result = calculate_match_score(v_dict, m_dict, r_dict)
    if not match_result["is_eligible"]:
        raise HTTPException(
            status_code=400,
            detail=f"You are not eligible for this role: {match_result['ineligibility_reason']}.",
        )

    # Check scheduling conflicts with existing confirmed assignments
    conflict = check_volunteer_schedule_conflict(db, profile.id, m, target_role_id=role.id)
    if conflict:
        raise HTTPException(status_code=409, detail=conflict)

    # Check if already applied or invited
    existing = db.query(Application).filter(
        Application.mission_role_id == role.id,
        Application.volunteer_id == profile.id
    ).first()
    if existing:
        if existing.status == "invited":
            existing.status = "applied"
            existing.match_score = match_result["total_score"]
            existing.score_breakdown = match_result["breakdown"]
            db.commit()
            return {"message": "Accepted invitation and applied!", "status": existing.status, "match_score": existing.match_score}
        raise HTTPException(
            status_code=409,
            detail=f"Duplicate application blocked. Current status: {existing.status}"
        )

    application = Application(
        mission_role_id=role.id,
        volunteer_id=profile.id,
        status="applied",
        match_score=match_result["total_score"],
        score_breakdown=match_result["breakdown"]
    )
    db.add(application)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate application blocked by database constraint.")
    db.refresh(application)

    if m.organisation and m.organisation.user_id:
        create_notification(
            db=db,
            recipient_user_id=m.organisation.user_id,
            notification_type="application_received",
            title="New Volunteer Application",
            message=f"{profile.name} applied for '{role.role_name}' in '{m.title}' (Match: {application.match_score}/100).",
            related_mission_id=m.id,
            related_assignment_id=application.id,
            event_key=f"app_recv_{application.id}",
        )
        db.commit()

    return {"message": "Application submitted successfully!", "status": "applied", "match_score": application.match_score}


@app.get("/api/volunteer/applications", response_model=List[schemas.ApplicationResponseSchema])
def get_my_applications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "volunteer":
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    profile = current_user.volunteer_profile
    if not profile:
        return []

    apps = db.query(Application).filter(Application.volunteer_id == profile.id).order_by(Application.updated_at.desc()).all()
    results = []
    for a in apps:
        m = a.role.mission
        results.append({
            "id": a.id,
            "mission_role_id": a.mission_role_id,
            "role_name": a.role.role_name,
            "mission_id": m.id,
            "mission_title": m.title,
            "mission_date": m.date,
            "volunteer_id": a.volunteer_id,
            "volunteer_name": a.volunteer.name,
            "status": a.status,
            "match_score": a.match_score,
            "score_breakdown": a.score_breakdown or {},
            "updated_at": a.updated_at
        })
    return results


@app.post("/api/applications/invite")
def invite_volunteer(
    volunteer_id: int,
    mission_role_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Only organisations can invite volunteers.")

    role = db.query(MissionRole).filter(MissionRole.id == mission_role_id).first()
    if not role or not role.mission:
        raise HTTPException(status_code=404, detail="Mission role not found.")
    if role.mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized role access.")

    validate_mission_open_for_applications(role.mission)

    volunteer = db.query(VolunteerProfile).filter(VolunteerProfile.id == volunteer_id).first()
    if not volunteer:
        raise HTTPException(status_code=404, detail="Volunteer not found.")
    if volunteer.user and not getattr(volunteer.user, "is_active", True):
        raise HTTPException(status_code=400, detail="Cannot invite a suspended volunteer account.")

    existing = db.query(Application).filter(
        Application.mission_role_id == role.id,
        Application.volunteer_id == volunteer.id
    ).first()
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"Volunteer already in application records with status: {existing.status}"
        )

    v_dict = _build_vol_dict(volunteer)
    m = role.mission
    m_dict = _build_mission_dict(m)
    r_dict = {
        "role_name": role.role_name,
        "required_skills": role.required_skills or [],
        "beginner_friendly": role.beginner_friendly
    }
    match_result = calculate_match_score(v_dict, m_dict, r_dict)
    if not match_result["is_eligible"]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot invite ineligible volunteer '{volunteer.name}': {match_result['ineligibility_reason']}."
        )

    conflict = check_volunteer_schedule_conflict(db, volunteer.id, m, target_role_id=role.id)
    if conflict:
        raise HTTPException(status_code=409, detail=conflict)

    application = Application(
        mission_role_id=role.id,
        volunteer_id=volunteer.id,
        status="invited",
        match_score=match_result["total_score"],
        score_breakdown=match_result["breakdown"]
    )
    db.add(application)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate invitation blocked by database constraint.")
    db.refresh(application)

    if volunteer.user_id:
        create_notification(
            db=db,
            recipient_user_id=volunteer.user_id,
            notification_type="mission_invitation",
            title="Mission Invitation Received",
            message=f"You have been invited to join '{m.title}' as '{role.role_name}' on {m.date}.",
            related_mission_id=m.id,
            related_assignment_id=application.id,
            action_url="/volunteer/my-missions",
            event_key=f"m_invite_{application.id}",
            send_sms=True,
            sms_message=f"SevaPath: You have been invited to join '{m.title}' on {m.date}. Please open your dashboard to confirm your participation.",
        )
        db.commit()

    return {"message": f"Successfully invited {volunteer.name} to {role.role_name}!", "status": "invited"}


@app.patch("/api/applications/{application_id}/status")
def update_application_status(
    application_id: int,
    data: schemas.ApplicationStatusUpdateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")

    application = db.query(Application).filter(Application.id == application_id).first()
    if not application:
        raise HTTPException(status_code=404, detail="Application not found.")

    role = application.role
    mission = role.mission
    if mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized to manage this mission.")

    if mission.status in ("cancelled", "completed"):
        raise HTTPException(status_code=400, detail=f"Cannot modify selections for a '{mission.status}' mission.")

    allowed = ["applied", "invited", "selected_primary", "selected_backup", "not_selected"]
    if data.status not in allowed:
        raise HTTPException(status_code=400, detail=f"Status must be one of: {allowed}")

    if data.status in ("selected_primary", "selected_backup"):
        # Revalidate eligibility on selection review
        v = application.volunteer
        if v.user and not getattr(v.user, "is_active", True):
            raise HTTPException(status_code=400, detail="Cannot select a suspended volunteer account.")

        v_dict = _build_vol_dict(v)
        m_dict = _build_mission_dict(mission)
        r_dict = {
            "role_name": role.role_name,
            "required_skills": role.required_skills or [],
            "beginner_friendly": role.beginner_friendly,
        }
        match_result = calculate_match_score(v_dict, m_dict, r_dict)
        if not match_result["is_eligible"]:
            raise HTTPException(
                status_code=400,
                detail=f"Volunteer '{v.name}' is no longer eligible for '{role.role_name}': {match_result['ineligibility_reason']}."
            )
        application.match_score = match_result["total_score"]
        application.score_breakdown = match_result["breakdown"]

        # Check scheduling conflict
        conflict = check_volunteer_schedule_conflict(
            db, v.id, mission, target_role_id=role.id, exclude_application_id=application.id
        )
        if conflict:
            raise HTTPException(status_code=409, detail=conflict)

        # Enforce primary capacity limit
        if data.status == "selected_primary":
            current_primary_count = db.query(Application).filter(
                Application.mission_role_id == role.id,
                Application.status == "selected_primary",
                Application.id != application.id,
            ).count()
            if current_primary_count >= (role.people_needed or 1):
                raise HTTPException(
                    status_code=400,
                    detail=f"Role '{role.role_name}' is already at full primary capacity ({role.people_needed}/{role.people_needed}). Select as Backup instead."
                )

    application.status = data.status
    if data.status == "selected_primary":
        application.assignment_type = "primary"
    elif data.status == "selected_backup":
        application.assignment_type = "backup"
    db.commit()
    db.refresh(application)

    if data.status in ("selected_primary", "selected_backup") and application.volunteer and application.volunteer.user_id:
        role_label = "Primary" if data.status == "selected_primary" else "Backup"
        create_notification(
            db=db,
            recipient_user_id=application.volunteer.user_id,
            notification_type="volunteer_selected",
            title=f"Selected as {role_label} Volunteer",
            message=f"You were selected as {role_label} for '{role.role_name}' in '{mission.title}' ({mission.date}). Confirm in My Missions.",
            related_mission_id=mission.id,
            related_assignment_id=application.id,
            action_url="/volunteer/my-missions",
            event_key=f"vol_sel_{application.id}_{data.status}",
        )
        db.commit()

    return {"message": "Status updated successfully", "status": application.status}


@app.get("/api/missions/{mission_id}/applicants")
def get_mission_applicants(
    mission_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")

    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != current_user.organisation_profile.id:
        raise HTTPException(status_code=403, detail="Unauthorized to view this mission.")

    m_dict = _build_mission_dict(mission)
    all_volunteers = db.query(VolunteerProfile).all()
    roles_data = []

    for role in mission.roles:
        r_dict = {
            "role_name": role.role_name,
            "required_skills": role.required_skills or [],
            "beginner_friendly": role.beginner_friendly
        }

        apps = db.query(Application).filter(Application.mission_role_id == role.id).all()
        applicants_list = []
        applied_vol_ids = set()
        primary_count = 0
        backup_count = 0

        for a in apps:
            applied_vol_ids.add(a.volunteer_id)
            if a.status == "selected_primary":
                primary_count += 1
            elif a.status == "selected_backup":
                backup_count += 1
            v = a.volunteer
            conflict = check_volunteer_schedule_conflict(
                db, v.id, mission, target_role_id=role.id, exclude_application_id=a.id
            )
            rel_info = calculate_volunteer_reliability(db, v.id)
            ver_ev = get_volunteer_verified_evidence(db, v.id)
            ranked_score = apply_reliability_ranking(a.match_score, rel_info)
            applicants_list.append({
                "application_id": a.id,
                "volunteer_id": v.id,
                "name": v.name,
                "age": v.age,
                "contact": v.contact,
                "skills": v.skills or [],
                "experience_level": v.experience_level,
                "neighbourhood_name": v.neighbourhood_name,
                "willingness_to_learn": v.willingness_to_learn,
                "match_score": a.match_score,
                "ranking_score": ranked_score,
                "reliability": rel_info,
                "verified_evidence": ver_ev,
                "breakdown": a.score_breakdown or {},
                "status": a.status,
                "schedule_conflict": conflict,
            })

        applicants_list.sort(key=lambda x: (x["ranking_score"], x["match_score"], -x["volunteer_id"]), reverse=True)

        non_applicants = []
        for v in all_volunteers:
            if v.id in applied_vol_ids:
                continue
            if v.user and not getattr(v.user, "is_active", True):
                continue
            v_dict = _build_vol_dict(v)
            score_data = calculate_match_score(v_dict, m_dict, r_dict)
            if score_data["is_eligible"]:
                conflict = check_volunteer_schedule_conflict(db, v.id, mission, target_role_id=role.id)
                if conflict:
                    continue
                rel_info = calculate_volunteer_reliability(db, v.id)
                ver_ev = get_volunteer_verified_evidence(db, v.id)
                ranked_score = apply_reliability_ranking(score_data["total_score"], rel_info)
                non_applicants.append({
                    "volunteer_id": v.id,
                    "name": v.name,
                    "age": v.age,
                    "contact": v.contact,
                    "skills": v.skills or [],
                    "experience_level": v.experience_level,
                    "neighbourhood_name": v.neighbourhood_name,
                    "distance_km": score_data["distance_km"],
                    "match_score": score_data["total_score"],
                    "ranking_score": ranked_score,
                    "reliability": rel_info,
                    "verified_evidence": ver_ev,
                    "breakdown": score_data["breakdown"],
                    "willingness_to_learn": v.willingness_to_learn
                })

        non_applicants.sort(key=lambda x: (x["ranking_score"], x["match_score"], -x["volunteer_id"]), reverse=True)

        people_needed = max(1, role.people_needed or 1)
        remaining_positions = max(0, people_needed - primary_count)

        roles_data.append({
            "role_id": role.id,
            "role_name": role.role_name,
            "required_skills": role.required_skills or [],
            "qualifications": role.qualifications,
            "responsibilities": role.responsibilities,
            "people_needed": people_needed,
            "primary_selected_count": primary_count,
            "backup_selected_count": backup_count,
            "remaining_positions": remaining_positions,
            "beginner_friendly": role.beginner_friendly,
            "applicants": applicants_list,
            "matched_non_applicants": non_applicants[:5]
        })

    return {
        "mission_id": mission.id,
        "title": mission.title,
        "cause": mission.cause,
        "date": mission.date,
        "time_slot": mission.time_slot,
        "status": mission.status,
        "location": f"{mission.neighbourhood_name}, {mission.city}",
        "roles": roles_data
    }


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": "SevaPath", "version": "1.0.0"}

