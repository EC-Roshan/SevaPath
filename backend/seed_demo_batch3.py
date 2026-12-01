"""
Explicitly invoked, idempotent, non-destructive demonstration seed script for SevaPath.
Creates synthetic completed historical missions, verified attendance, verified tasks,
training records, two-way feedback, verified volunteer experience, achievements, and
impact reports so Growth, Reliability, and Impact dashboards can be demonstrated immediately.

Usage:
  cd backend
  .\\venv\\Scripts\\python.exe seed_demo_batch3.py
"""
import datetime
from database import SessionLocal
from migrations import run_non_destructive_migrations
from models import (
    User,
    VolunteerProfile,
    OrganisationProfile,
    VerificationDocument,
    Mission,
    MissionRole,
    Application,
    Attendance,
    MissionTask,
    TaskAssignment,
    TrainingModule,
    TrainingAssignment,
    TrainingProgress,
    VolunteerFeedback,
    OrganisationFeedback,
    MissionImpactReport,
)
from auth import get_password_hash
from growth_service import generate_verified_experience_for_mission, _record_skill_verification


def seed_batch3_demo():
    run_non_destructive_migrations()
    db = SessionLocal()
    try:
        org = db.query(OrganisationProfile).filter(OrganisationProfile.org_name.like("%Seva Relief%")).first()
        if not org:
            print("[DemoSeed] Verified demo NGO not found. Run main.py or seed.py first.")
            return

        org.verification_status = "verified"

        aarav = db.query(VolunteerProfile).filter(VolunteerProfile.name == "Aarav Sharma").first()
        neha = db.query(VolunteerProfile).filter(VolunteerProfile.name == "Dr. Neha Saxena").first()
        vikram = db.query(VolunteerProfile).filter(VolunteerProfile.name == "Vikram Malhotra").first()
        if not (aarav and neha and vikram):
            print("[DemoSeed] Seed volunteers not found.")
            return

        # Create 3 historical completed missions (idempotent by title) so Neha & Aarav have established reliability
        today = datetime.date.today()
        hist_specs = [
            {
                "title": "[Demo History] Winter Ration Kit Distribution #1",
                "cause": "Food Relief",
                "days_ago": 21,
                "unit_type": "meals distributed",
                "units": 250,
                "beneficiaries": 120,
                "vols": [neha, aarav],
            },
            {
                "title": "[Demo History] Community Hygiene & First Aid Camp #2",
                "cause": "Healthcare",
                "days_ago": 14,
                "unit_type": "participants supported",
                "units": 180,
                "beneficiaries": 180,
                "vols": [neha, vikram],
            },
            {
                "title": "[Demo History] Neighbourhood Meal Packing Drive #3",
                "cause": "Food Relief",
                "days_ago": 7,
                "unit_type": "meals distributed",
                "units": 320,
                "beneficiaries": 160,
                "vols": [neha, aarav, vikram],
            },
        ]

        created_missions = 0
        for spec in hist_specs:
            existing_m = db.query(Mission).filter(Mission.title == spec["title"], Mission.org_id == org.id).first()
            if existing_m:
                continue

            m_date = (today - datetime.timedelta(days=spec["days_ago"])).isoformat()
            m = Mission(
                org_id=org.id,
                title=spec["title"],
                description="Synthetic historical demonstration mission for SevaPath Growth & Reliability.",
                cause=spec["cause"],
                date=m_date,
                start_time="09:00",
                end_time="13:00",
                time_slot="Morning (09:00 - 13:00)",
                location_lat=26.8467,
                location_lng=80.9462,
                neighbourhood_name="Hazratganj",
                city="Lucknow",
                status="completed",
                completed_at=datetime.datetime.utcnow() - datetime.timedelta(days=spec["days_ago"]),
                completion_notes="Historical demo fixture completed.",
            )
            db.add(m)
            db.flush()

            role = MissionRole(
                mission_id=m.id,
                role_name="Community Relief Volunteer",
                required_skills=["Packaging", "First Aid"] if spec["cause"] == "Healthcare" else ["Packaging", "Communication"],
                people_needed=len(spec["vols"]),
                beginner_friendly=True,
            )
            db.add(role)
            db.flush()

            task = MissionTask(
                mission_id=m.id,
                mission_role_id=role.id,
                title="Coordinate & Deliver Community Kits",
                priority="high",
                status="verified",
            )
            db.add(task)
            db.flush()

            for v in spec["vols"]:
                app = Application(
                    mission_role_id=role.id,
                    volunteer_id=v.id,
                    status="confirmed",
                    assignment_type="primary",
                    match_score=88.0,
                    readiness_status="ready",
                    confirmed_at=datetime.datetime.utcnow() - datetime.timedelta(days=spec["days_ago"] + 1),
                )
                db.add(app)
                db.flush()

                att = Attendance(
                    mission_id=m.id,
                    volunteer_id=v.id,
                    assignment_id=app.id,
                    check_in_time=datetime.datetime.utcnow() - datetime.timedelta(days=spec["days_ago"], hours=4),
                    check_out_time=datetime.datetime.utcnow() - datetime.timedelta(days=spec["days_ago"]),
                    status="verified",
                    total_duration_minutes=240,
                    verified_at=datetime.datetime.utcnow() - datetime.timedelta(days=spec["days_ago"]),
                )
                db.add(att)
                db.add(TaskAssignment(task_id=task.id, volunteer_id=v.id, status="verified", completion_note="Verified"))

                # Org -> Vol feedback
                db.add(OrganisationFeedback(
                    mission_id=m.id,
                    org_id=org.id,
                    volunteer_id=v.id,
                    application_id=app.id,
                    overall_rating=5,
                    punctuality_rating=5,
                    task_completion_rating=5,
                    communication_rating=5,
                    teamwork_rating=5,
                    responsibility_rating=5,
                    observed_skills=role.required_skills,
                    constructive_feedback="Dependable and proactive throughout the drive.",
                    recommended_for_future=True,
                ))
                # Vol -> Org feedback
                db.add(VolunteerFeedback(
                    mission_id=m.id,
                    volunteer_id=v.id,
                    org_id=org.id,
                    application_id=app.id,
                    overall_rating=5,
                    coordination_rating=5,
                    communication_rating=5,
                    task_clarity_rating=5,
                    support_rating=5,
                    learning_rating=5,
                    written_feedback="Well organized community drive!",
                    would_volunteer_again=True,
                ))
                for sk in role.required_skills:
                    _record_skill_verification(db, v.id, sk, "organisation_verified", m.id, org.id)

            db.flush()
            generate_verified_experience_for_mission(db, m)

            db.add(MissionImpactReport(
                mission_id=m.id,
                org_id=org.id,
                objective=f"Serve community via {spec['title']}",
                outcome_summary=f"Delivered {spec['units']} {spec['unit_type']} reaching {spec['beneficiaries']} beneficiaries.",
                beneficiaries_reached=spec["beneficiaries"],
                service_units_delivered=float(spec["units"]),
                unit_type=spec["unit_type"],
                verified_volunteers_count=len(spec["vols"]),
                verified_hours_total=round((len(spec["vols"]) * 240) / 60.0, 2),
                ai_narrative_summary=(
                    f"Verified participation: {len(spec['vols'])} volunteers contributed {len(spec['vols']) * 4.0} verified hours. "
                    f"Organisation-reported outcome: {spec['beneficiaries']} beneficiaries reached and {spec['units']} {spec['unit_type']}."
                ),
                ai_narrative_source="fallback",
            ))
            created_missions += 1

        # 2. Ensure one pending NGO verification request exists (idempotent)
        pending_email = "pending_org@sevapath.org"
        pending_user = db.query(User).filter(User.email == pending_email).first()
        if not pending_user:
            pending_user = User(
                email=pending_email,
                hashed_password=get_password_hash("Password123!"),
                role="organisation",
                is_active=True,
            )
            db.add(pending_user)
            db.flush()
            pending_org = OrganisationProfile(
                user_id=pending_user.id,
                org_name="Lucknow Care Collective (Demo Pending)",
                description="Synthetic demonstration NGO awaiting Admin verification review.",
                location_city="Lucknow",
                verification_status="pending",
                verification_submitted_at=datetime.datetime.utcnow(),
                registration_number="UP-LKO-DEMO-2026",
            )
            db.add(pending_org)
            db.flush()
            db.add(VerificationDocument(
                org_id=pending_org.id,
                doc_type="registration_certificate",
                file_name="demo_ngo_registration_certificate.pdf",
                content_type="application/pdf",
                file_size=1024,
                stored_path="uploads/demo_ngo_registration_certificate.pdf",
            ))

        # 3. Ensure at least 3 suitable upcoming missions with dynamic dates exist (idempotent)
        days_to_sun = 6 - today.weekday()
        if days_to_sun <= 0:
            days_to_sun += 7
        next_sunday = today + datetime.timedelta(days=days_to_sun)
        upcoming_specs = [
            {
                "title": "[Demo Upcoming] Sunday Community Food & Hygiene Drive",
                "cause": "Food Relief",
                "date": next_sunday.isoformat(),
                "start_time": "09:00",
                "end_time": "13:00",
                "time_slot": "Morning (09:00 - 13:00)",
                "role_name": "Meal Packing & Distribution Lead",
                "skills": ["Packaging", "Communication"],
                "beginner_friendly": True,
                "people_needed": 2,
            },
            {
                "title": "[Demo Upcoming] Youth Digital & Career Mentorship Clinic",
                "cause": "Education",
                "date": (next_sunday + datetime.timedelta(days=7)).isoformat(),
                "start_time": "14:00",
                "end_time": "17:00",
                "time_slot": "Afternoon (14:00 - 17:00)",
                "role_name": "Hands-on Coding & Math Mentor",
                "skills": ["Teaching", "Python"],
                "beginner_friendly": False,
                "people_needed": 2,
            },
            {
                "title": "[Demo Upcoming] Gomti Riverfront Clean-Up & First Aid",
                "cause": "Environment",
                "date": (next_sunday + datetime.timedelta(days=14)).isoformat(),
                "start_time": "09:00",
                "end_time": "12:00",
                "time_slot": "Morning (09:00 - 12:00)",
                "role_name": "Field Clean-Up & Safety Volunteer",
                "skills": ["First Aid", "Teamwork"],
                "beginner_friendly": True,
                "people_needed": 3,
            },
        ]

        created_upcoming = 0
        priya = db.query(VolunteerProfile).filter(VolunteerProfile.name == "Priya Verma").first()
        for idx, uspec in enumerate(upcoming_specs):
            ex_up = db.query(Mission).filter(Mission.title == uspec["title"], Mission.org_id == org.id).first()
            if ex_up:
                continue
            dl_date = (datetime.date.fromisoformat(uspec["date"]) - datetime.timedelta(days=1)).isoformat()
            um = Mission(
                org_id=org.id,
                title=uspec["title"],
                description="Synthetic upcoming demonstration mission with dynamic future dates.",
                cause=uspec["cause"],
                date=uspec["date"],
                start_time=uspec["start_time"],
                end_time=uspec["end_time"],
                time_slot=uspec["time_slot"],
                application_deadline=dl_date,
                confirmation_deadline=dl_date,
                location_lat=26.8467,
                location_lng=80.9462,
                neighbourhood_name="Hazratganj",
                city="Lucknow",
                status="recruiting",
                ai_generated=False,
                ai_reviewed=True,
            )
            db.add(um)
            db.flush()
            ur = MissionRole(
                mission_id=um.id,
                role_name=uspec["role_name"],
                required_skills=uspec["skills"],
                people_needed=uspec["people_needed"],
                beginner_friendly=uspec["beginner_friendly"],
            )
            db.add(ur)
            db.flush()

            # Add training module & sample primary/backup candidates on first upcoming mission
            if idx == 0:
                tm = TrainingModule(
                    org_id=org.id,
                    mission_id=um.id,
                    mission_role_id=ur.id,
                    title="Food Safety & Community Briefing (Demo)",
                    description="Quick orientation for Sunday distribution volunteers.",
                    estimated_minutes=15,
                    is_required=True,
                    instructions="Review hygiene steps, wear comfortable shoes, and carry your volunteer ID.",
                    checklist_steps=["Wear comfortable shoes", "Carry volunteer ID", "Sanitize hands before packing"],
                    knowledge_check=[
                        {"question": "What should you do before packing meals?", "options": ["Sanitize hands", "Skip briefing"], "correct_index": 0}
                    ],
                )
                db.add(tm)
                db.flush()
                for cand, a_type, a_status in [
                    (neha, "primary", "confirmed"),
                    (aarav, "primary", "awaiting_confirmation"),
                    (priya or vikram, "backup", "standby"),
                ]:
                    if cand:
                        ap = Application(
                            mission_role_id=ur.id,
                            volunteer_id=cand.id,
                            status=a_status,
                            assignment_type=a_type,
                            match_score=89.0 if cand == neha else 84.0,
                            readiness_status="ready" if a_status == "confirmed" else "pending_confirmation",
                        )
                        db.add(ap)
                        db.flush()
                        ta = TrainingAssignment(
                            module_id=tm.id,
                            volunteer_id=cand.id,
                            mission_id=um.id,
                            mission_role_id=ur.id,
                        )
                        db.add(ta)
                        db.flush()
                        db.add(TrainingProgress(
                            assignment_id=ta.id,
                            volunteer_id=cand.id,
                            status="completed" if a_status == "confirmed" else "not_started",
                            completed_steps=[0, 1, 2] if a_status == "confirmed" else [],
                            quiz_score=100.0 if a_status == "confirmed" else None,
                            quiz_passed=True if a_status == "confirmed" else False,
                            completed_at=datetime.datetime.utcnow() if a_status == "confirmed" else None,
                        ))
            created_upcoming += 1

        db.commit()
        print(
            f"[DemoSeed] Added {created_missions} synthetic historical completed missions "
            f"and {created_upcoming} upcoming demo missions (idempotent)."
        )
    finally:
        db.close()


if __name__ == "__main__":
    seed_batch3_demo()
