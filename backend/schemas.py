from typing import List, Optional, Dict, Any
from pydantic import BaseModel, EmailStr

# Auth Schemas
class UserSignup(BaseModel):
    email: EmailStr
    password: str
    role: str  # "volunteer" or "organisation"
    name: Optional[str] = None  # Full name or Org name
    age: Optional[int] = 22
    contact: Optional[str] = None
    interests: Optional[List[str]] = []
    skills: Optional[List[str]] = []
    experience_level: Optional[str] = "beginner"  # beginner, some, experienced
    availability: Optional[Dict[str, Any]] = {"days": ["Saturday", "Sunday"], "hours": ["Morning"]}
    location_lat: Optional[float] = 26.8467
    location_lng: Optional[float] = 80.9462
    neighbourhood_name: Optional[str] = "Hazratganj"
    max_distance_km: Optional[float] = 10.0
    willingness_to_learn: Optional[bool] = True
    org_name: Optional[str] = None
    location_city: Optional[str] = "Lucknow"
    description: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    email: str
    role: str

    class Config:
        from_attributes = True

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]

# Volunteer Profile
class VolunteerProfileSchema(BaseModel):
    id: Optional[int] = None
    name: str
    age: Optional[int] = None
    contact: Optional[str] = None
    interests: List[str] = []
    skills: List[str] = []
    experience_level: str = "beginner"  # beginner, some, experienced
    availability: Dict[str, Any] = {"days": [], "hours": []}
    location_lat: float
    location_lng: float
    neighbourhood_name: str
    max_distance_km: float = 10.0
    willingness_to_learn: bool = True
    country_code: Optional[str] = "+91"
    phone_e164: Optional[str] = None
    sms_consent: Optional[bool] = False
    sms_preferences: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True

# Organisation Profile & Verification
class VerificationDocumentSchema(BaseModel):
    id: int
    doc_type: str
    file_name: str
    content_type: Optional[str] = None
    file_size: int = 0
    uploaded_at: Any

    class Config:
        from_attributes = True


class OrganisationProfileSchema(BaseModel):
    id: Optional[int] = None
    org_name: str
    contact: Optional[str] = None
    location_city: str = "Lucknow"
    description: Optional[str] = None
    registration_number: Optional[str] = None
    darpan_id: Optional[str] = None
    org_type: Optional[str] = None
    official_email: Optional[str] = None
    registered_address: Optional[str] = None
    verification_status: Optional[str] = "not_submitted"
    rejection_reason: Optional[str] = None
    verification_submitted_at: Optional[Any] = None
    verification_reviewed_at: Optional[Any] = None
    verification_documents: Optional[List[VerificationDocumentSchema]] = []

    class Config:
        from_attributes = True


class OrganisationVerificationSubmitSchema(BaseModel):
    org_name: str
    registration_number: str
    darpan_id: Optional[str] = None
    org_type: str
    official_email: EmailStr
    contact: str
    registered_address: str
    description: str


# Mission & Roles
class MissionRoleSchema(BaseModel):
    id: Optional[int] = None
    role_name: str
    required_skills: List[str] = []
    qualifications: Optional[str] = None
    responsibilities: Optional[str] = None
    people_needed: int = 1
    beginner_friendly: bool = False

    class Config:
        from_attributes = True


class MissionCreateSchema(BaseModel):
    title: str
    description: Optional[str] = None
    cause: str
    date: str
    time_slot: str
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    application_deadline: Optional[str] = None
    location_lat: float
    location_lng: float
    neighbourhood_name: str
    city: str = "Lucknow"
    status: Optional[str] = "draft"  # draft or published
    ai_generated: Optional[bool] = False
    ai_reviewed: Optional[bool] = True
    roles: List[MissionRoleSchema]


class MissionUpdateSchema(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    cause: Optional[str] = None
    date: Optional[str] = None
    time_slot: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    application_deadline: Optional[str] = None
    location_lat: Optional[float] = None
    location_lng: Optional[float] = None
    neighbourhood_name: Optional[str] = None
    city: Optional[str] = None
    ai_reviewed: Optional[bool] = None
    roles: Optional[List[MissionRoleSchema]] = None
    confirm_volunteer_reconfirmation: Optional[bool] = False


class MissionStatusTransitionSchema(BaseModel):
    status: str
    reason: Optional[str] = None


class MissionRescheduleSchema(BaseModel):
    date: str
    time_slot: str
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    application_deadline: Optional[str] = None
    confirm_volunteer_reconfirmation: Optional[bool] = False


class MissionResponseSchema(BaseModel):
    id: int
    org_id: int
    org_name: Optional[str] = None
    org_verification_status: Optional[str] = None
    title: str
    description: Optional[str] = None
    cause: str
    date: str
    time_slot: str
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    application_deadline: Optional[str] = None
    location_lat: float
    location_lng: float
    neighbourhood_name: str
    city: str
    status: str = "published"
    ai_generated: bool = False
    ai_reviewed: bool = True
    needs_reconfirmation: bool = False
    cancellation_reason: Optional[str] = None
    created_at: Any
    updated_at: Optional[Any] = None
    roles: List[MissionRoleSchema]

    class Config:
        from_attributes = True

# AI Parsing
class ParseMissionRequest(BaseModel):
    prompt: str

# Application Schemas
class ApplicationCreateSchema(BaseModel):
    mission_role_id: int

class ApplicationStatusUpdateSchema(BaseModel):
    status: str  # applied, invited, selected_primary, selected_backup, not_selected

class ApplicationResponseSchema(BaseModel):
    id: int
    mission_role_id: int
    role_name: str
    mission_id: int
    mission_title: str
    mission_date: str
    volunteer_id: int
    volunteer_name: str
    status: str
    match_score: float
    score_breakdown: Dict[str, Any]
    updated_at: Any

    class Config:
        from_attributes = True

# Match Recommendation
class MatchRecommendationSchema(BaseModel):
    mission_id: int
    mission_title: str
    mission_cause: str
    mission_date: str
    mission_time_slot: str
    neighbourhood_name: str
    city: str
    org_name: str
    role_id: int
    role_name: str
    required_skills: List[str]
    beginner_friendly: bool
    people_needed: int
    match_score: float
    distance_km: float
    is_eligible: bool
    breakdown: Dict[str, float]
    why_fits_you: str
    application_status: Optional[str] = None  # None, "applied", "invited", etc.
    mission_status: Optional[str] = "published"
    org_verification_status: Optional[str] = "verified"
    verified_evidence: Optional[Dict[str, Any]] = None
    reliability: Optional[Dict[str, Any]] = None
    explanation_source: Optional[str] = "fallback"


# Admin Schemas (Task 2 & 3)
class AdminAccountStatusSchema(BaseModel):
    is_active: bool


class AdminVerificationDecisionSchema(BaseModel):
    decision: str  # "verified" or "rejected"
    rejection_reason: Optional[str] = None


# Smart Team Composer Schemas (Task 5)
class TeamMemberInputSchema(BaseModel):
    mission_role_id: int
    volunteer_id: int
    assignment_type: str = "primary"  # "primary" or "backup"
    is_leader: bool = False
    mentor_volunteer_id: Optional[int] = None
    match_score: Optional[float] = None
    recommendation_reason: Optional[str] = None


class TeamSaveSchema(BaseModel):
    leader_volunteer_id: Optional[int] = None
    notes: Optional[str] = None
    members: List[TeamMemberInputSchema]


# -------------------------------------------------------------
# BATCH 2 SCHEMAS (TASKS 6 - 10)
# -------------------------------------------------------------

class KnowledgeCheckQuestion(BaseModel):
    question: str
    options: List[str]
    correct_index: int = 0


class TrainingModuleCreateSchema(BaseModel):
    mission_id: Optional[int] = None
    mission_role_id: Optional[int] = None
    title: str
    description: str
    estimated_minutes: int = 15
    is_required: bool = True
    instructions: str
    checklist_steps: List[str] = []
    safety_guidelines: Optional[str] = None
    preparation_guidelines: Optional[str] = None
    resource_links: List[str] = []
    knowledge_check: List[KnowledgeCheckQuestion] = []


class TrainingAssignSchema(BaseModel):
    volunteer_ids: List[int]
    mission_id: Optional[int] = None
    mission_role_id: Optional[int] = None


class TrainingProgressUpdateSchema(BaseModel):
    status: str  # not_started, in_progress, completed
    completed_steps: Optional[List[int]] = None
    quiz_answers: Optional[List[int]] = None


class MentorAssignSchema(BaseModel):
    mission_id: int
    mission_role_id: Optional[int] = None
    mentor_volunteer_id: int
    beginner_volunteer_id: int


class MentoringUpdateSchema(BaseModel):
    status: Optional[str] = None  # assigned, in_progress, completed
    guidance_notes: Optional[str] = None
    beginner_confirmed: Optional[bool] = None


class AssignmentActionSchema(BaseModel):
    reason: Optional[str] = None


class ManualBackupOfferSchema(BaseModel):
    vacated_application_id: int
    replacement_volunteer_id: int


class AttendanceActionSchema(BaseModel):
    remarks: Optional[str] = None
    correction_reason: Optional[str] = None
    status: Optional[str] = None


class MissionTaskCreateSchema(BaseModel):
    mission_role_id: Optional[int] = None
    title: str
    description: Optional[str] = None
    priority: str = "medium"
    assigned_volunteer_ids: List[int] = []


class TaskReassignSchema(BaseModel):
    volunteer_ids: List[int]


class TaskVolunteerUpdateSchema(BaseModel):
    status: str  # in_progress, completed
    completion_note: Optional[str] = None


class TaskResolutionSchema(BaseModel):
    status: str  # verified, cancelled
    resolution_note: Optional[str] = None


class MissionCompleteSchema(BaseModel):
    completion_notes: Optional[str] = None


# -------------------------------------------------------------
# BATCH 3 SCHEMAS (TASKS 11 - 14)
# -------------------------------------------------------------

class VolunteerFeedbackCreateSchema(BaseModel):
    overall_rating: int
    coordination_rating: int
    communication_rating: int
    task_clarity_rating: int
    support_rating: int
    learning_rating: int
    written_feedback: Optional[str] = None
    would_volunteer_again: bool = True


class OrganisationFeedbackCreateSchema(BaseModel):
    volunteer_id: int
    overall_rating: int
    punctuality_rating: int
    task_completion_rating: int
    communication_rating: int
    teamwork_rating: int
    responsibility_rating: int
    learning_progress_rating: Optional[int] = None
    observed_skills: List[str] = []
    constructive_feedback: Optional[str] = None
    recommended_for_future: bool = True


class SkillVerifySchema(BaseModel):
    volunteer_id: int
    skill_name: str
    mission_id: Optional[int] = None


class MissionImpactReportCreateSchema(BaseModel):
    objective: str
    outcome_summary: str
    beneficiaries_reached: int = 0
    service_units_delivered: float = 0.0
    unit_type: str = "participants supported"
    challenges_encountered: Optional[str] = None
    lessons_learned: Optional[str] = None
    future_recommendations: Optional[str] = None
    ai_narrative_summary: Optional[str] = None
    generate_ai_summary: bool = False

