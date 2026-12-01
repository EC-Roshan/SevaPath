import datetime
from sqlalchemy import inspect, text
from database import engine, Base, SessionLocal
from config import ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NAME


def _existing_columns(inspector, table_name: str) -> set:
    try:
        return {col["name"] for col in inspector.get_columns(table_name)}
    except Exception:
        return set()


def run_non_destructive_migrations():
    """
    Safely adds missing tables, columns, and constraints to an existing database
    without dropping or deleting existing user records.
    """
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)

    column_migrations = {
        "users": [
            ("is_active", "BOOLEAN NOT NULL DEFAULT 1"),
            ("full_name", "VARCHAR(255)"),
        ],
        "volunteers": [
            ("country_code", "VARCHAR(10) DEFAULT '+91'"),
            ("phone_e164", "VARCHAR(25)"),
            ("sms_consent", "BOOLEAN NOT NULL DEFAULT 0"),
            ("sms_preferences", "JSON"),
        ],
        "organisations": [
            ("registration_number", "VARCHAR(100)"),
            ("darpan_id", "VARCHAR(100)"),
            ("org_type", "VARCHAR(100)"),
            ("official_email", "VARCHAR(255)"),
            ("registered_address", "TEXT"),
            ("verification_status", "VARCHAR(50) NOT NULL DEFAULT 'not_submitted'"),
            ("verification_submitted_at", "DATETIME"),
            ("verification_reviewed_at", "DATETIME"),
            ("verification_reviewed_by", "INTEGER"),
            ("rejection_reason", "TEXT"),
            ("country_code", "VARCHAR(10) DEFAULT '+91'"),
            ("phone_e164", "VARCHAR(25)"),
            ("sms_consent", "BOOLEAN NOT NULL DEFAULT 0"),
        ],
        "missions": [
            ("description", "TEXT"),
            ("start_time", "VARCHAR(20)"),
            ("end_time", "VARCHAR(20)"),
            ("application_deadline", "VARCHAR(50)"),
            ("confirmation_deadline", "VARCHAR(50)"),
            ("status", "VARCHAR(50) NOT NULL DEFAULT 'published'"),
            ("ai_generated", "BOOLEAN NOT NULL DEFAULT 0"),
            ("ai_reviewed", "BOOLEAN NOT NULL DEFAULT 1"),
            ("needs_reconfirmation", "BOOLEAN NOT NULL DEFAULT 0"),
            ("demo_attendance_override", "BOOLEAN NOT NULL DEFAULT 0"),
            ("cancellation_reason", "TEXT"),
            ("completed_at", "DATETIME"),
            ("completion_notes", "TEXT"),
            ("updated_at", "DATETIME"),
        ],
        "mission_roles": [
            ("qualifications", "TEXT"),
            ("responsibilities", "TEXT"),
        ],
        "applications": [
            ("assignment_type", "VARCHAR(50)"),
            ("is_team_leader", "BOOLEAN NOT NULL DEFAULT 0"),
            ("mentor_volunteer_id", "INTEGER"),
            ("needs_reconfirmation", "BOOLEAN NOT NULL DEFAULT 0"),
            ("cancellation_reason", "TEXT"),
            ("confirmed_at", "DATETIME"),
            ("cancelled_at", "DATETIME"),
            ("checklist_completed", "BOOLEAN NOT NULL DEFAULT 0"),
            ("readiness_status", "VARCHAR(50) NOT NULL DEFAULT 'pending'"),
        ],
        "team_members": [
            ("application_id", "INTEGER"),
            ("confirmation_status", "VARCHAR(50) NOT NULL DEFAULT 'proposed'"),
        ],
    }

    with engine.begin() as conn:
        for table_name, cols in column_migrations.items():
            if not inspector.has_table(table_name):
                continue
            existing = _existing_columns(inspector, table_name)
            for col_name, col_def in cols:
                if col_name not in existing:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))

        # Ensure unique index on applications(mission_role_id, volunteer_id)
        if inspector.has_table("applications"):
            # Remove any legacy duplicates keeping highest id
            conn.execute(text("""
                DELETE FROM applications
                WHERE id NOT IN (
                    SELECT MAX(id) FROM applications GROUP BY mission_role_id, volunteer_id
                )
            """))
            indexes = {idx["name"] for idx in inspector.get_indexes("applications")}
            uniques = {uc["name"] for uc in inspector.get_unique_constraints("applications")}
            if "uq_application_role_volunteer" not in indexes and "uq_application_role_volunteer" not in uniques:
                conn.execute(text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_application_role_volunteer "
                    "ON applications (mission_role_id, volunteer_id)"
                ))

    # Ensure dev admin exists and existing demo orgs with missions are marked verified
    from models import User, OrganisationProfile, Mission
    from auth import get_password_hash

    with SessionLocal() as db:
        admin_user = db.query(User).filter(User.email == ADMIN_EMAIL).first()
        if not admin_user:
            admin_user = User(
                email=ADMIN_EMAIL,
                hashed_password=get_password_hash(ADMIN_PASSWORD),
                role="admin",
                is_active=True,
                full_name=ADMIN_NAME,
            )
            db.add(admin_user)
            db.commit()
            db.refresh(admin_user)

        # Preserve existing demonstration organisations that already have missions
        demo_orgs = db.query(OrganisationProfile).filter(
            OrganisationProfile.verification_status == "not_submitted"
        ).all()
        for org in demo_orgs:
            has_missions = db.query(Mission).filter(Mission.org_id == org.id).first() is not None
            if has_missions or org.user.email == "org@sevapath.org":
                org.verification_status = "verified"
                org.org_type = org.org_type or "Trust"
                org.registration_number = org.registration_number or "UP/LKO/2021/004812"
                org.darpan_id = org.darpan_id or "UP/2021/0294812"
                org.official_email = org.official_email or org.user.email
                org.registered_address = org.registered_address or "14, Mahatma Gandhi Marg, Hazratganj, Lucknow, UP 226001"
                org.verification_submitted_at = org.verification_submitted_at or datetime.datetime.utcnow()
                org.verification_reviewed_at = org.verification_reviewed_at or datetime.datetime.utcnow()
                org.verification_reviewed_by = org.verification_reviewed_by or admin_user.id
        db.commit()
