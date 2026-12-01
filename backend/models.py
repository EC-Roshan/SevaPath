import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, JSON, UniqueConstraint
from sqlalchemy.orm import relationship
from database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(50), nullable=False)  # "volunteer", "organisation", or "admin"
    is_active = Column(Boolean, default=True, nullable=False)
    full_name = Column(String(255), nullable=True)  # Used for admin or general display
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    volunteer_profile = relationship("VolunteerProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    organisation_profile = relationship("OrganisationProfile", back_populates="user", foreign_keys="[OrganisationProfile.user_id]", uselist=False, cascade="all, delete-orphan")


class VolunteerProfile(Base):
    __tablename__ = "volunteers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    name = Column(String(255), nullable=False)
    age = Column(Integer, nullable=True)
    contact = Column(String(100), nullable=True)
    interests = Column(JSON, default=list)  # ["Food Relief", "Education"]
    skills = Column(JSON, default=list)  # ["Cooking", "Logistics"]
    experience_level = Column(String(50), default="beginner")  # "beginner", "some", "experienced"
    availability = Column(JSON, default=lambda: {"days": [], "hours": []})  # {"days": ["Sunday"], "hours": ["Morning"]}
    location_lat = Column(Float, nullable=False)
    location_lng = Column(Float, nullable=False)
    neighbourhood_name = Column(String(255), nullable=False)
    max_distance_km = Column(Float, default=10.0)
    willingness_to_learn = Column(Boolean, default=True)
    country_code = Column(String(10), default="+91")
    phone_e164 = Column(String(25), nullable=True)
    sms_consent = Column(Boolean, default=False, nullable=False)
    sms_preferences = Column(
        JSON,
        default=lambda: {
            "invitations": True,
            "confirmations": True,
            "reminders": True,
            "replacements": True,
            "cancellations": True,
        },
    )

    user = relationship("User", back_populates="volunteer_profile")
    applications = relationship("Application", back_populates="volunteer", foreign_keys="[Application.volunteer_id]", cascade="all, delete-orphan")


class OrganisationProfile(Base):
    __tablename__ = "organisations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    org_name = Column(String(255), nullable=False)
    contact = Column(String(100), nullable=True)
    location_city = Column(String(100), default="Lucknow")
    description = Column(Text, nullable=True)

    # Verification fields (Task 3)
    registration_number = Column(String(100), nullable=True)
    darpan_id = Column(String(100), nullable=True)
    org_type = Column(String(100), nullable=True)  # Trust, Society, Section 8, Community Group
    official_email = Column(String(255), nullable=True)
    registered_address = Column(Text, nullable=True)
    verification_status = Column(String(50), default="not_submitted", nullable=False)  # not_submitted, pending, verified, rejected
    verification_submitted_at = Column(DateTime, nullable=True)
    verification_reviewed_at = Column(DateTime, nullable=True)
    verification_reviewed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    rejection_reason = Column(Text, nullable=True)
    country_code = Column(String(10), default="+91")
    phone_e164 = Column(String(25), nullable=True)
    sms_consent = Column(Boolean, default=False, nullable=False)

    user = relationship("User", back_populates="organisation_profile", foreign_keys=[user_id])
    missions = relationship("Mission", back_populates="organisation", cascade="all, delete-orphan")
    verification_documents = relationship("VerificationDocument", back_populates="organisation", cascade="all, delete-orphan")


class VerificationDocument(Base):
    __tablename__ = "verification_documents"

    id = Column(Integer, primary_key=True, index=True)
    org_id = Column(Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False)
    doc_type = Column(String(100), nullable=False)  # registration_certificate, supporting_document
    file_name = Column(String(255), nullable=False)
    content_type = Column(String(100), nullable=True)
    file_size = Column(Integer, default=0)
    stored_path = Column(String(500), nullable=False)
    uploaded_at = Column(DateTime, default=datetime.datetime.utcnow)

    organisation = relationship("OrganisationProfile", back_populates="verification_documents")


class Mission(Base):
    __tablename__ = "missions"

    id = Column(Integer, primary_key=True, index=True)
    org_id = Column(Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    cause = Column(String(100), nullable=False)  # e.g. "Food Relief", "Education"
    date = Column(String(50), nullable=False)  # YYYY-MM-DD
    time_slot = Column(String(100), nullable=False)  # e.g. "Morning", "Afternoon", "09:00 - 13:00"
    start_time = Column(String(20), nullable=True)  # HH:MM (24h)
    end_time = Column(String(20), nullable=True)  # HH:MM (24h)
    application_deadline = Column(String(50), nullable=True)  # YYYY-MM-DD
    confirmation_deadline = Column(String(50), nullable=True)  # YYYY-MM-DD
    location_lat = Column(Float, nullable=False)
    location_lng = Column(Float, nullable=False)
    neighbourhood_name = Column(String(255), nullable=False)
    city = Column(String(100), default="Lucknow")
    status = Column(String(50), default="published", nullable=False)  # draft, published, recruiting, preparing, ready, in_progress, completed, cancelled
    ai_generated = Column(Boolean, default=False, nullable=False)
    ai_reviewed = Column(Boolean, default=True, nullable=False)
    needs_reconfirmation = Column(Boolean, default=False, nullable=False)
    demo_attendance_override = Column(Boolean, default=False, nullable=False)
    cancellation_reason = Column(Text, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    completion_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    organisation = relationship("OrganisationProfile", back_populates="missions")
    roles = relationship("MissionRole", back_populates="mission", cascade="all, delete-orphan")
    team = relationship("MissionTeam", back_populates="mission", uselist=False, cascade="all, delete-orphan")


class MissionRole(Base):
    __tablename__ = "mission_roles"

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=False)
    role_name = Column(String(255), nullable=False)
    required_skills = Column(JSON, default=list)  # ["Cooking", "First Aid"]
    qualifications = Column(Text, nullable=True)
    responsibilities = Column(Text, nullable=True)
    people_needed = Column(Integer, default=1)
    beginner_friendly = Column(Boolean, default=False)

    mission = relationship("Mission", back_populates="roles")
    applications = relationship("Application", back_populates="role", cascade="all, delete-orphan")


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("mission_role_id", "volunteer_id", name="uq_application_role_volunteer"),
    )

    id = Column(Integer, primary_key=True, index=True)
    mission_role_id = Column(Integer, ForeignKey("mission_roles.id", ondelete="CASCADE"), nullable=False)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(50), default="applied")
    # applied, invited, selected_primary, selected_backup, awaiting_confirmation,
    # confirmed, declined, cancelled, standby, replacement_offered, not_selected
    assignment_type = Column(String(50), nullable=True)  # primary, backup
    is_team_leader = Column(Boolean, default=False, nullable=False)
    mentor_volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="SET NULL"), nullable=True)
    needs_reconfirmation = Column(Boolean, default=False, nullable=False)
    cancellation_reason = Column(Text, nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    checklist_completed = Column(Boolean, default=False, nullable=False)
    readiness_status = Column(String(50), default="pending", nullable=False)  # pending, training_required, mentor_support_required, ready
    match_score = Column(Float, default=0.0)
    score_breakdown = Column(JSON, default=dict)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    role = relationship("MissionRole", back_populates="applications")
    volunteer = relationship("VolunteerProfile", back_populates="applications", foreign_keys=[volunteer_id])
    mentor = relationship("VolunteerProfile", foreign_keys=[mentor_volunteer_id])


class MissionTeam(Base):
    __tablename__ = "mission_teams"

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), unique=True, nullable=False)
    leader_volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(50), default="proposed", nullable=False)  # proposed, saved, finalized
    notes = Column(Text, nullable=True)
    summary_json = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    mission = relationship("Mission", back_populates="team")
    members = relationship("TeamMember", back_populates="team", cascade="all, delete-orphan")


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = (
        UniqueConstraint("team_id", "mission_role_id", "volunteer_id", name="uq_team_role_volunteer"),
    )

    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("mission_teams.id", ondelete="CASCADE"), nullable=False)
    mission_role_id = Column(Integer, ForeignKey("mission_roles.id", ondelete="CASCADE"), nullable=False)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    application_id = Column(Integer, ForeignKey("applications.id", ondelete="SET NULL"), nullable=True)
    assignment_type = Column(String(50), default="primary", nullable=False)  # primary, backup
    confirmation_status = Column(String(50), default="proposed", nullable=False)
    is_leader = Column(Boolean, default=False, nullable=False)
    mentor_volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="SET NULL"), nullable=True)
    match_score = Column(Float, default=0.0)
    recommendation_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    team = relationship("MissionTeam", back_populates="members")
    role = relationship("MissionRole")
    volunteer = relationship("VolunteerProfile", foreign_keys=[volunteer_id])
    mentor = relationship("VolunteerProfile", foreign_keys=[mentor_volunteer_id])


# -------------------------------------------------------------
# BATCH 2: TRAINING & MENTORING (TASK 6)
# -------------------------------------------------------------

class TrainingModule(Base):
    __tablename__ = "training_modules"

    id = Column(Integer, primary_key=True, index=True)
    org_id = Column(Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=True)
    mission_role_id = Column(Integer, ForeignKey("mission_roles.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    estimated_minutes = Column(Integer, default=15)
    is_required = Column(Boolean, default=True, nullable=False)
    instructions = Column(Text, nullable=False)
    checklist_steps = Column(JSON, default=list)
    safety_guidelines = Column(Text, nullable=True)
    preparation_guidelines = Column(Text, nullable=True)
    resource_links = Column(JSON, default=list)
    knowledge_check = Column(JSON, default=list)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    organisation = relationship("OrganisationProfile")
    mission = relationship("Mission")
    role = relationship("MissionRole")
    assignments = relationship("TrainingAssignment", back_populates="module", cascade="all, delete-orphan")


class TrainingAssignment(Base):
    __tablename__ = "training_assignments"
    __table_args__ = (
        UniqueConstraint("module_id", "volunteer_id", "mission_id", name="uq_training_assign_mod_vol_mission"),
    )

    id = Column(Integer, primary_key=True, index=True)
    module_id = Column(Integer, ForeignKey("training_modules.id", ondelete="CASCADE"), nullable=False)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=True)
    mission_role_id = Column(Integer, ForeignKey("mission_roles.id", ondelete="SET NULL"), nullable=True)
    assigned_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    assigned_at = Column(DateTime, default=datetime.datetime.utcnow)

    module = relationship("TrainingModule", back_populates="assignments")
    volunteer = relationship("VolunteerProfile")
    mission = relationship("Mission")
    role = relationship("MissionRole")
    progress = relationship("TrainingProgress", back_populates="assignment", uselist=False, cascade="all, delete-orphan")


class TrainingProgress(Base):
    __tablename__ = "training_progress"

    id = Column(Integer, primary_key=True, index=True)
    assignment_id = Column(Integer, ForeignKey("training_assignments.id", ondelete="CASCADE"), unique=True, nullable=False)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(50), default="not_started", nullable=False)  # not_started, in_progress, completed
    completed_steps = Column(JSON, default=list)
    quiz_score = Column(Float, nullable=True)
    quiz_passed = Column(Boolean, default=False, nullable=False)
    org_verified = Column(Boolean, default=False, nullable=False)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    assignment = relationship("TrainingAssignment", back_populates="progress")
    volunteer = relationship("VolunteerProfile")


class MentoringSession(Base):
    __tablename__ = "mentoring_sessions"
    __table_args__ = (
        UniqueConstraint("mission_id", "beginner_volunteer_id", name="uq_mentoring_mission_beginner"),
    )

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=False)
    mission_role_id = Column(Integer, ForeignKey("mission_roles.id", ondelete="SET NULL"), nullable=True)
    mentor_volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    beginner_volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(50), default="assigned", nullable=False)  # assigned, in_progress, completed
    guidance_notes = Column(Text, nullable=True)
    beginner_confirmed = Column(Boolean, default=False, nullable=False)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    mission = relationship("Mission")
    role = relationship("MissionRole")
    mentor = relationship("VolunteerProfile", foreign_keys=[mentor_volunteer_id])
    beginner = relationship("VolunteerProfile", foreign_keys=[beginner_volunteer_id])


# -------------------------------------------------------------
# BATCH 2: BACKUP ACTIVATION LOGS (TASK 8)
# -------------------------------------------------------------

class BackupActivationLog(Base):
    __tablename__ = "backup_activation_logs"

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=False)
    mission_role_id = Column(Integer, ForeignKey("mission_roles.id", ondelete="CASCADE"), nullable=False)
    vacated_volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="SET NULL"), nullable=True)
    vacated_application_id = Column(Integer, ForeignKey("applications.id", ondelete="SET NULL"), nullable=True)
    replacement_volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="SET NULL"), nullable=True)
    replacement_application_id = Column(Integer, ForeignKey("applications.id", ondelete="SET NULL"), nullable=True)
    trigger_reason = Column(String(100), nullable=False)  # declined, cancelled, missed_deadline, absent, ineligible, manual_override
    selection_explanation = Column(Text, nullable=True)
    status = Column(String(50), default="offered", nullable=False)  # offered, accepted, declined, unfilled
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)


# -------------------------------------------------------------
# BATCH 2: NOTIFICATIONS, SMS LOGS & REMINDERS (TASK 9)
# -------------------------------------------------------------

class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    recipient_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    notification_type = Column(String(100), nullable=False)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    related_mission_id = Column(Integer, ForeignKey("missions.id", ondelete="SET NULL"), nullable=True)
    related_assignment_id = Column(Integer, nullable=True)
    action_url = Column(String(255), nullable=True)
    event_key = Column(String(255), unique=True, index=True, nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class SMSDeliveryLog(Base):
    __tablename__ = "sms_delivery_logs"

    id = Column(Integer, primary_key=True, index=True)
    recipient_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notification_id = Column(Integer, ForeignKey("notifications.id", ondelete="SET NULL"), nullable=True)
    event_type = Column(String(100), nullable=False)
    masked_phone = Column(String(30), nullable=False)
    message_body = Column(Text, nullable=False)
    delivery_mode = Column(String(30), default="demo", nullable=False)  # demo, live
    provider = Column(String(30), default="twilio", nullable=False)
    provider_message_id = Column(String(100), nullable=True)
    delivery_status = Column(String(50), default="simulated", nullable=False)
    # simulated, pending, provider_accepted, sent, delivered, failed, skipped
    attempt_count = Column(Integer, default=1, nullable=False)
    error_description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class MissionReminder(Base):
    __tablename__ = "mission_reminders"
    __table_args__ = (
        UniqueConstraint("mission_id", "user_id", "reminder_type", name="uq_reminder_mission_user_type"),
    )

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reminder_type = Column(String(50), nullable=False)  # 24h_before, 2h_before, confirmation_deadline
    scheduled_for = Column(DateTime, nullable=False)
    sent_at = Column(DateTime, nullable=True)
    status = Column(String(30), default="pending", nullable=False)  # pending, sent, skipped


# -------------------------------------------------------------
# BATCH 2: ATTENDANCE & TASK EXECUTION (TASK 10)
# -------------------------------------------------------------

class Attendance(Base):
    __tablename__ = "attendance"

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=False)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    assignment_id = Column(Integer, ForeignKey("applications.id", ondelete="CASCADE"), unique=True, nullable=False)
    check_in_time = Column(DateTime, nullable=True)
    check_out_time = Column(DateTime, nullable=True)
    status = Column(String(50), default="not_checked_in", nullable=False)
    # not_checked_in, checked_in, checked_out, verified, absent
    verified_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    total_duration_minutes = Column(Integer, nullable=True)
    remarks = Column(Text, nullable=True)
    correction_reason = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    mission = relationship("Mission")
    volunteer = relationship("VolunteerProfile")
    assignment = relationship("Application")


class MissionTask(Base):
    __tablename__ = "mission_tasks"

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=False)
    mission_role_id = Column(Integer, ForeignKey("mission_roles.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    priority = Column(String(30), default="medium", nullable=False)  # low, medium, high
    status = Column(String(50), default="pending", nullable=False)  # pending, in_progress, completed, verified, cancelled
    resolution_note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    mission = relationship("Mission")
    role = relationship("MissionRole")
    assignments = relationship("TaskAssignment", back_populates="task", cascade="all, delete-orphan")


class TaskAssignment(Base):
    __tablename__ = "task_assignments"
    __table_args__ = (
        UniqueConstraint("task_id", "volunteer_id", name="uq_task_volunteer"),
    )

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("mission_tasks.id", ondelete="CASCADE"), nullable=False)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(50), default="pending", nullable=False)  # pending, in_progress, completed, verified
    completion_note = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    verified_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at = Column(DateTime, nullable=True)

    task = relationship("MissionTask", back_populates="assignments")
    volunteer = relationship("VolunteerProfile")


# -------------------------------------------------------------
# BATCH 3: TWO-WAY FEEDBACK (TASK 11)
# -------------------------------------------------------------

class VolunteerFeedback(Base):
    __tablename__ = "volunteer_feedback"
    __table_args__ = (
        UniqueConstraint("mission_id", "volunteer_id", name="uq_vol_feedback_mission_vol"),
    )

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=False)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    org_id = Column(Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False)
    application_id = Column(Integer, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    overall_rating = Column(Integer, nullable=False)
    coordination_rating = Column(Integer, nullable=False)
    communication_rating = Column(Integer, nullable=False)
    task_clarity_rating = Column(Integer, nullable=False)
    support_rating = Column(Integer, nullable=False)
    learning_rating = Column(Integer, nullable=False)
    written_feedback = Column(Text, nullable=True)
    would_volunteer_again = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    mission = relationship("Mission")
    volunteer = relationship("VolunteerProfile")
    organisation = relationship("OrganisationProfile")


class OrganisationFeedback(Base):
    __tablename__ = "organisation_feedback"
    __table_args__ = (
        UniqueConstraint("mission_id", "volunteer_id", name="uq_org_feedback_mission_vol"),
    )

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=False)
    org_id = Column(Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    application_id = Column(Integer, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    overall_rating = Column(Integer, nullable=False)
    punctuality_rating = Column(Integer, nullable=False)
    task_completion_rating = Column(Integer, nullable=False)
    communication_rating = Column(Integer, nullable=False)
    teamwork_rating = Column(Integer, nullable=False)
    responsibility_rating = Column(Integer, nullable=False)
    learning_progress_rating = Column(Integer, nullable=True)
    observed_skills = Column(JSON, default=list)
    constructive_feedback = Column(Text, nullable=True)
    recommended_for_future = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    mission = relationship("Mission")
    organisation = relationship("OrganisationProfile")
    volunteer = relationship("VolunteerProfile")


# -------------------------------------------------------------
# BATCH 3: VERIFIED EXPERIENCE, SKILLS & ACHIEVEMENTS (TASK 12)
# -------------------------------------------------------------

class VolunteerExperience(Base):
    __tablename__ = "volunteer_experience"
    __table_args__ = (
        UniqueConstraint("mission_id", "volunteer_id", name="uq_vol_exp_mission_vol"),
    )

    id = Column(Integer, primary_key=True, index=True)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=False)
    org_id = Column(Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False)
    application_id = Column(Integer, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False)
    role_name = Column(String(255), nullable=False)
    mission_completion_date = Column(String(50), nullable=False)
    verified_duration_minutes = Column(Integer, default=0, nullable=False)
    verified_tasks_count = Column(Integer, default=0, nullable=False)
    demonstrated_skills = Column(JSON, default=list)
    completed_training_titles = Column(JSON, default=list)
    verified_at = Column(DateTime, default=datetime.datetime.utcnow)

    volunteer = relationship("VolunteerProfile")
    mission = relationship("Mission")
    organisation = relationship("OrganisationProfile")


class SkillVerification(Base):
    __tablename__ = "skill_verifications"
    __table_args__ = (
        UniqueConstraint("volunteer_id", "skill_name", "evidence_source", "mission_id", name="uq_skill_ver_vol_skill_src_m"),
    )

    id = Column(Integer, primary_key=True, index=True)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    skill_name = Column(String(150), nullable=False)
    evidence_source = Column(String(100), nullable=False)  # training_completed, verified_task, organisation_verified
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), nullable=True)
    org_id = Column(Integer, ForeignKey("organisations.id", ondelete="SET NULL"), nullable=True)
    verified_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at = Column(DateTime, default=datetime.datetime.utcnow)

    volunteer = relationship("VolunteerProfile")


class VolunteerAchievement(Base):
    __tablename__ = "volunteer_achievements"
    __table_args__ = (
        UniqueConstraint("volunteer_id", "achievement_key", name="uq_vol_achievement_key"),
    )

    id = Column(Integer, primary_key=True, index=True)
    volunteer_id = Column(Integer, ForeignKey("volunteers.id", ondelete="CASCADE"), nullable=False)
    achievement_key = Column(String(100), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    awarded_at = Column(DateTime, default=datetime.datetime.utcnow)

    volunteer = relationship("VolunteerProfile")


# -------------------------------------------------------------
# BATCH 3: COMMUNITY IMPACT REPORTS (TASK 14)
# -------------------------------------------------------------

class MissionImpactReport(Base):
    __tablename__ = "mission_impact_reports"

    id = Column(Integer, primary_key=True, index=True)
    mission_id = Column(Integer, ForeignKey("missions.id", ondelete="CASCADE"), unique=True, nullable=False)
    org_id = Column(Integer, ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False)
    objective = Column(Text, nullable=False)
    outcome_summary = Column(Text, nullable=False)
    beneficiaries_reached = Column(Integer, default=0, nullable=False)
    service_units_delivered = Column(Float, default=0.0, nullable=False)
    unit_type = Column(String(100), default="participants supported", nullable=False)
    verified_volunteers_count = Column(Integer, default=0, nullable=False)
    verified_hours_total = Column(Float, default=0.0, nullable=False)
    challenges_encountered = Column(Text, nullable=True)
    lessons_learned = Column(Text, nullable=True)
    future_recommendations = Column(Text, nullable=True)
    ai_narrative_summary = Column(Text, nullable=True)
    ai_narrative_source = Column(String(30), nullable=True)  # gemini | fallback
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    mission = relationship("Mission")
    organisation = relationship("OrganisationProfile")

