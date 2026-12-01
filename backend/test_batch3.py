import os
import tempfile
import datetime
import unittest

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["GEMINI_API_KEY"] = ""
os.environ["SMS_ENABLED"] = "false"
os.environ["SMS_MODE"] = "demo"

from fastapi.testclient import TestClient
from main import app
from config import ADMIN_EMAIL, ADMIN_PASSWORD
from database import SessionLocal
from models import (
    VolunteerProfile,
    OrganisationProfile,
    Mission,
    MissionRole,
    Application,
    Attendance,
    VolunteerExperience,
    OrganisationFeedback,
)
from growth_service import (
    compute_system_experience_level,
    generate_verified_experience_for_mission,
)
from reliability_service import (
    calculate_volunteer_reliability,
    apply_reliability_ranking,
)


def upcoming_sunday() -> str:
    today = datetime.date.today()
    days_ahead = 6 - today.weekday()
    if days_ahead <= 0:
        days_ahead += 7
    return (today + datetime.timedelta(days=days_ahead)).isoformat()


class Batch3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_tmp_db.name)
        except Exception:
            pass

    def _h(self, token: str):
        return {"Authorization": f"Bearer {token}"}

    def _login(self, email: str, password: str = "Password123!") -> str:
        r = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(r.status_code, 200, f"Login failed for {email}: {r.text}")
        return r.json()["access_token"]

    def test_01_experience_level_thresholds(self):
        self.assertEqual(compute_system_experience_level(0, 0.0), "Beginner")
        self.assertEqual(compute_system_experience_level(2, 15.0), "Beginner")
        self.assertEqual(compute_system_experience_level(3, 9.5), "Beginner")
        self.assertEqual(compute_system_experience_level(3, 10.0), "Developing Volunteer")
        self.assertEqual(compute_system_experience_level(8, 29.0), "Developing Volunteer")
        self.assertEqual(compute_system_experience_level(8, 30.0), "Experienced Volunteer")
        self.assertEqual(compute_system_experience_level(15, 60.0), "Community Leader")

    def test_02_zero_data_dashboards_and_role_restrictions(self):
        # Volunteer impact & growth with zero completed missions
        priya_tok = self._login("priya@example.com")
        r_g = self.client.get("/api/volunteer/growth", headers=self._h(priya_tok))
        self.assertEqual(r_g.status_code, 200)
        self.assertEqual(r_g.json()["stats"]["total_completed_missions"], 0)
        self.assertEqual(r_g.json()["system_experience_level"], "Beginner")
        self.assertIsNone(r_g.json()["reliability"]["reliability_score"])
        self.assertEqual(r_g.json()["reliability"]["confidence"], "new_volunteer")

        r_imp = self.client.get("/api/volunteer/impact", headers=self._h(priya_tok))
        self.assertEqual(r_imp.status_code, 200)
        self.assertEqual(r_imp.json()["personal_contribution"]["completed_missions"], 0)

        # Role restrictions: volunteer cannot access org impact or admin impact
        self.assertEqual(self.client.get("/api/organisation/impact", headers=self._h(priya_tok)).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/impact", headers=self._h(priya_tok)).status_code, 403)

    def test_03_reliability_exclusions_and_bounded_ranking(self):
        with SessionLocal() as db:
            org = db.query(OrganisationProfile).first()
            rohan = db.query(VolunteerProfile).filter(VolunteerProfile.name == "Rohan Gupta").first()
            self.assertIsNotNone(rohan)

            # 1. Org-cancelled mission and justified cancellation must be EXCLUDED from reliability
            m_cancel = Mission(
                org_id=org.id,
                title="Cancelled Test Mission",
                cause="Food Relief",
                date=upcoming_sunday(),
                time_slot="Morning",
                location_lat=26.8467,
                location_lng=80.9462,
                neighbourhood_name="Hazratganj",
                status="cancelled",
            )
            db.add(m_cancel)
            db.flush()
            r_cancel = MissionRole(mission_id=m_cancel.id, role_name="Helper", people_needed=1)
            db.add(r_cancel)
            db.flush()
            db.add(Application(
                mission_role_id=r_cancel.id, volunteer_id=rohan.id, status="confirmed", assignment_type="primary"
            ))

            # 2. Approved/medical cancellation on an active mission must be EXCLUDED
            m_other = Mission(
                org_id=org.id,
                title="Active Mission With Justified Cancel",
                cause="Food Relief",
                date=upcoming_sunday(),
                time_slot="Afternoon",
                location_lat=26.8467,
                location_lng=80.9462,
                neighbourhood_name="Hazratganj",
                status="recruiting",
            )
            db.add(m_other)
            db.flush()
            r_other = MissionRole(mission_id=m_other.id, role_name="Helper", people_needed=1)
            db.add(r_other)
            db.flush()
            db.add(Application(
                mission_role_id=r_other.id,
                volunteer_id=rohan.id,
                status="cancelled",
                assignment_type="primary",
                cancellation_reason="Medical emergency approved by coordinator",
            ))
            db.commit()

            rel_rohan = calculate_volunteer_reliability(db, rohan.id)
            self.assertEqual(rel_rohan["resolved_outcomes"], 0)
            self.assertEqual(rel_rohan["confidence"], "new_volunteer")
            self.assertEqual(rel_rohan["reliability_adjustment"], 0.0)

            # 3. Create 3 completed missions for Meera Iyer -> established_history (+2.5 max adjustment)
            meera = db.query(VolunteerProfile).filter(VolunteerProfile.name == "Meera Iyer").first()
            for idx in range(3):
                m = Mission(
                    org_id=org.id,
                    title=f"Meera Historical Mission {idx}",
                    cause="Education",
                    date=(datetime.date.today() - datetime.timedelta(days=10 + idx)).isoformat(),
                    time_slot="Morning",
                    location_lat=26.8467,
                    location_lng=80.9462,
                    neighbourhood_name="Hazratganj",
                    status="completed",
                )
                db.add(m)
                db.flush()
                rl = MissionRole(mission_id=m.id, role_name="Mentor", people_needed=1)
                db.add(rl)
                db.flush()
                ap = Application(
                    mission_role_id=rl.id, volunteer_id=meera.id, status="confirmed", assignment_type="primary"
                )
                db.add(ap)
                db.flush()
                db.add(Attendance(
                    mission_id=m.id, volunteer_id=meera.id, assignment_id=ap.id,
                    status="verified", total_duration_minutes=240,
                ))
                db.add(OrganisationFeedback(
                    mission_id=m.id, org_id=org.id, volunteer_id=meera.id, application_id=ap.id,
                    overall_rating=5, punctuality_rating=5, task_completion_rating=5,
                    communication_rating=5, teamwork_rating=5, responsibility_rating=5,
                ))
            db.commit()

            rel_meera = calculate_volunteer_reliability(db, meera.id)
            self.assertEqual(rel_meera["confidence"], "established_history")
            self.assertGreaterEqual(rel_meera["reliability_score"], 90.0)
            self.assertLessEqual(rel_meera["reliability_adjustment"], 2.5)
            self.assertGreater(rel_meera["reliability_adjustment"], 0.0)
            self.assertEqual(apply_reliability_ranking(80.0, rel_meera), round(80.0 + rel_meera["reliability_adjustment"], 1))

            # 4. Verified no-show reduces reliability
            ananya = db.query(VolunteerProfile).filter(VolunteerProfile.name == "Ananya Singh").first()
            m_ns = Mission(
                org_id=org.id,
                title="No-Show Test Mission",
                cause="Education",
                date=(datetime.date.today() - datetime.timedelta(days=5)).isoformat(),
                time_slot="Morning",
                location_lat=26.8467,
                location_lng=80.9462,
                neighbourhood_name="Hazratganj",
                status="completed",
            )
            db.add(m_ns)
            db.flush()
            rl_ns = MissionRole(mission_id=m_ns.id, role_name="Tutor", people_needed=1)
            db.add(rl_ns)
            db.flush()
            ap_ns = Application(mission_role_id=rl_ns.id, volunteer_id=ananya.id, status="confirmed", assignment_type="primary")
            db.add(ap_ns)
            db.flush()
            db.add(Attendance(mission_id=m_ns.id, volunteer_id=ananya.id, assignment_id=ap_ns.id, status="absent"))
            db.commit()

            rel_ananya = calculate_volunteer_reliability(db, ananya.id)
            self.assertEqual(rel_ananya["reliability_score"], 0.0)
            # Limited history (1 outcome < 3) => adjustment stays 0.0
            self.assertEqual(rel_ananya["reliability_adjustment"], 0.0)

    def test_04_end_to_end_feedback_experience_growth_and_impact(self):
        org_tok = self._login("org@sevapath.org")
        aarav_tok = self._login("aarav@example.com")
        neha_tok = self._login("neha@example.com")
        vikram_tok = self._login("vikram@example.com")
        admin_tok = self._login(ADMIN_EMAIL, ADMIN_PASSWORD)

        # Create & publish a mission
        sunday = upcoming_sunday()
        r_m = self.client.post(
            "/api/missions",
            json={
                "title": "SevaPath Batch 3 Food Drive",
                "description": "End-to-end verification drive",
                "cause": "Food Relief",
                "date": sunday,
                "start_time": "09:00",
                "end_time": "13:00",
                "time_slot": "Morning (09:00 - 13:00)",
                "application_deadline": sunday,
                "location_lat": 26.8467,
                "location_lng": 80.9462,
                "neighbourhood_name": "Hazratganj",
                "city": "Lucknow",
                "status": "recruiting",
                "ai_generated": False,
                "ai_reviewed": True,
                "roles": [
                    {
                        "role_name": "Food Packing Volunteer",
                        "required_skills": ["Packaging"],
                        "people_needed": 1,
                        "beginner_friendly": True,
                    }
                ],
            },
            headers=self._h(org_tok),
        )
        self.assertEqual(r_m.status_code, 200, r_m.text)
        m_id = r_m.json()["id"]
        role_id = r_m.json()["roles"][0]["id"]

        # Aarav applies
        self.assertEqual(
            self.client.post("/api/applications/apply", json={"mission_role_id": role_id}, headers=self._h(aarav_tok)).status_code,
            200,
        )

        # Save & finalize team
        sugg = self.client.post(f"/api/missions/{m_id}/team/suggest", headers=self._h(org_tok)).json()
        self.assertTrue(len(sugg["primary_team"]) >= 1)
        prim = sugg["primary_team"][0]
        self.client.put(
            f"/api/missions/{m_id}/team",
            json={
                "leader_volunteer_id": prim["volunteer_id"],
                "members": [{
                    "mission_role_id": prim["mission_role_id"],
                    "volunteer_id": prim["volunteer_id"],
                    "assignment_type": "primary",
                    "is_leader": True,
                    "match_score": prim["match_score"],
                }],
            },
            headers=self._h(org_tok),
        )
        self.client.post(f"/api/missions/{m_id}/team/finalize", headers=self._h(org_tok))

        # Accept as assigned primary volunteer
        tok_by_name = {"Aarav Sharma": aarav_tok, "Dr. Neha Saxena": neha_tok, "Vikram Malhotra": vikram_tok}
        p_tok = tok_by_name.get(prim["volunteer_name"], aarav_tok)
        my_m = self.client.get("/api/volunteer/my-missions", headers=self._h(p_tok)).json()
        app_id = next(x["application_id"] for x in my_m if x["mission_id"] == m_id)
        self.assertEqual(
            self.client.post(f"/api/volunteer/assignments/{app_id}/accept", headers=self._h(p_tok)).status_code,
            200,
        )

        # Feedback before completion must fail
        r_early_fb = self.client.post(
            f"/api/volunteer/missions/{m_id}/feedback",
            json={
                "overall_rating": 5, "coordination_rating": 5, "communication_rating": 5,
                "task_clarity_rating": 5, "support_rating": 5, "learning_rating": 5,
            },
            headers=self._h(p_tok),
        )
        self.assertEqual(r_early_fb.status_code, 400)

        # Transition Ready -> In Progress -> Demo Override -> Check-in -> Task -> Check-out -> Verify -> Complete
        self.assertEqual(self.client.patch(f"/api/missions/{m_id}/status", json={"status": "ready"}, headers=self._h(org_tok)).status_code, 200)
        self.assertEqual(self.client.patch(f"/api/missions/{m_id}/status", json={"status": "in_progress"}, headers=self._h(org_tok)).status_code, 200)
        self.client.patch(f"/api/missions/{m_id}/demo-attendance-override?enabled=true", headers=self._h(org_tok))

        t_id = self.client.post(
            f"/api/missions/{m_id}/tasks",
            json={"mission_role_id": role_id, "title": "Pack Meals", "assigned_volunteer_ids": [prim["volunteer_id"]]},
            headers=self._h(org_tok),
        ).json()["task_id"]

        self.assertEqual(self.client.post(f"/api/volunteer/assignments/{app_id}/check-in", headers=self._h(p_tok)).status_code, 200)
        ta_id = self.client.get("/api/volunteer/active-mission", headers=self._h(p_tok)).json()[0]["tasks"][0]["task_assignment_id"]
        self.client.patch(f"/api/volunteer/task-assignments/{ta_id}", json={"status": "in_progress"}, headers=self._h(p_tok))
        self.client.patch(f"/api/volunteer/task-assignments/{ta_id}", json={"status": "completed"}, headers=self._h(p_tok))
        self.assertEqual(self.client.post(f"/api/volunteer/assignments/{app_id}/check-out", headers=self._h(p_tok)).status_code, 200)

        md = self.client.get(f"/api/missions/{m_id}/mission-day", headers=self._h(org_tok)).json()
        self.client.patch(f"/api/organisation/attendance/{md['confirmed_primary'][0]['attendance_id']}", json={"status": "verified"}, headers=self._h(org_tok))
        self.client.patch(f"/api/organisation/tasks/{t_id}/resolve", json={"status": "verified"}, headers=self._h(org_tok))
        self.assertEqual(self.client.post(f"/api/missions/{m_id}/complete", json={}, headers=self._h(org_tok)).status_code, 200)

        # Idempotent verified experience check: running generator again does not duplicate
        with SessionLocal() as db:
            m_obj = db.query(Mission).filter(Mission.id == m_id).first()
            self.assertEqual(generate_verified_experience_for_mission(db, m_obj), 0)
            exp_cnt = db.query(VolunteerExperience).filter(VolunteerExperience.mission_id == m_id).count()
            self.assertEqual(exp_cnt, 1)

        # Invalid rating (6) rejected
        r_bad_rate = self.client.post(
            f"/api/volunteer/missions/{m_id}/feedback",
            json={
                "overall_rating": 6, "coordination_rating": 5, "communication_rating": 5,
                "task_clarity_rating": 5, "support_rating": 5, "learning_rating": 5,
            },
            headers=self._h(p_tok),
        )
        self.assertEqual(r_bad_rate.status_code, 400)

        # Non-participant (Priya) cannot submit feedback
        priya_tok = self._login("priya@example.com")
        r_unauth_fb = self.client.post(
            f"/api/volunteer/missions/{m_id}/feedback",
            json={
                "overall_rating": 5, "coordination_rating": 5, "communication_rating": 5,
                "task_clarity_rating": 5, "support_rating": 5, "learning_rating": 5,
            },
            headers=self._h(priya_tok),
        )
        self.assertEqual(r_unauth_fb.status_code, 403)

        # Volunteer submits valid feedback; duplicate blocked (409)
        r_vol_fb = self.client.post(
            f"/api/volunteer/missions/{m_id}/feedback",
            json={
                "overall_rating": 5, "coordination_rating": 5, "communication_rating": 4,
                "task_clarity_rating": 5, "support_rating": 5, "learning_rating": 5,
                "written_feedback": "Well coordinated drive!", "would_volunteer_again": True,
            },
            headers=self._h(p_tok),
        )
        self.assertEqual(r_vol_fb.status_code, 200, r_vol_fb.text)
        r_vol_fb_dup = self.client.post(
            f"/api/volunteer/missions/{m_id}/feedback",
            json={
                "overall_rating": 5, "coordination_rating": 5, "communication_rating": 4,
                "task_clarity_rating": 5, "support_rating": 5, "learning_rating": 5,
            },
            headers=self._h(p_tok),
        )
        self.assertEqual(r_vol_fb_dup.status_code, 409)

        # Organisation submits volunteer evaluation; duplicate blocked (409)
        r_org_fb = self.client.post(
            f"/api/organisation/missions/{m_id}/feedback",
            json={
                "volunteer_id": prim["volunteer_id"],
                "overall_rating": 5, "punctuality_rating": 5, "task_completion_rating": 5,
                "communication_rating": 5, "teamwork_rating": 5, "responsibility_rating": 5,
                "observed_skills": ["Packaging"],
                "constructive_feedback": "Great effort!",
            },
            headers=self._h(org_tok),
        )
        self.assertEqual(r_org_fb.status_code, 200, r_org_fb.text)
        r_org_fb_dup = self.client.post(
            f"/api/organisation/missions/{m_id}/feedback",
            json={
                "volunteer_id": prim["volunteer_id"],
                "overall_rating": 5, "punctuality_rating": 5, "task_completion_rating": 5,
                "communication_rating": 5, "teamwork_rating": 5, "responsibility_rating": 5,
            },
            headers=self._h(org_tok),
        )
        self.assertEqual(r_org_fb_dup.status_code, 409)

        # Growth & Achievements & Contribution Summary
        r_growth = self.client.get("/api/volunteer/growth", headers=self._h(p_tok))
        self.assertEqual(r_growth.status_code, 200)
        g_json = r_growth.json()
        self.assertGreaterEqual(g_json["stats"]["total_completed_missions"], 1)
        self.assertTrue(any(a["achievement_key"] == "first_verified_mission" for a in g_json["achievements"]))
        self.assertTrue(len(g_json["skills_development"]["verified_evidence"]) >= 1)

        r_sum = self.client.get("/api/volunteer/contribution-summary", headers=self._h(p_tok))
        self.assertEqual(r_sum.status_code, 200)
        self.assertIn("prototype", r_sum.json()["record_label"].lower())

        # Impact Report submission & duplicate prevention
        r_rep = self.client.post(
            f"/api/organisation/missions/{m_id}/impact-report",
            json={
                "objective": "Distribute meal kits",
                "outcome_summary": "Distributed 150 meals.",
                "beneficiaries_reached": 150,
                "service_units_delivered": 150,
                "unit_type": "meals distributed",
                "generate_ai_summary": True,
            },
            headers=self._h(org_tok),
        )
        self.assertEqual(r_rep.status_code, 200, r_rep.text)
        self.assertEqual(r_rep.json()["ai_narrative_source"], "fallback")
        self.assertEqual(
            self.client.post(
                f"/api/organisation/missions/{m_id}/impact-report",
                json={"objective": "Dup", "outcome_summary": "Dup", "beneficiaries_reached": 10},
                headers=self._h(org_tok),
            ).status_code,
            409,
        )

        # Verify Org, Vol, and Admin Impact dashboards
        r_org_imp = self.client.get("/api/organisation/impact", headers=self._h(org_tok))
        self.assertEqual(r_org_imp.status_code, 200)
        self.assertGreaterEqual(r_org_imp.json()["kpis"]["completed_missions"], 1)
        self.assertGreaterEqual(r_org_imp.json()["kpis"]["reported_beneficiary_contacts"], 150)

        r_adm_imp = self.client.get("/api/admin/impact", headers=self._h(admin_tok))
        self.assertEqual(r_adm_imp.status_code, 200)
        self.assertGreaterEqual(r_adm_imp.json()["platform_kpis"]["impact_reports_submitted"], 1)

    def test_05_objective_punctuality_independent_of_org_feedback(self):
        """Subjective OrganisationFeedback must NOT alter objective reliability scoring; check_in_time DOES."""
        with SessionLocal() as db:
            org = db.query(OrganisationProfile).first()
            kabir = db.query(VolunteerProfile).filter(VolunteerProfile.name == "Kabir Khan").first()
            # Create a completed mission at 09:00 IST with Kabir checking in at 09:02 IST (03:32 UTC) -> 20/20 punctuality
            m_date = (datetime.date.today() - datetime.timedelta(days=3)).isoformat()
            mission_start_ist = datetime.datetime.strptime(f"{m_date} 09:00", "%Y-%m-%d %H:%M")
            on_time_utc = mission_start_ist - datetime.timedelta(hours=5, minutes=30) + datetime.timedelta(minutes=2)

            m = Mission(
                org_id=org.id,
                title="Objective Punctuality Mission",
                cause="Environment",
                date=m_date,
                start_time="09:00",
                end_time="12:00",
                time_slot="Morning (09:00 - 12:00)",
                location_lat=26.8467,
                location_lng=80.9462,
                neighbourhood_name="Hazratganj",
                status="completed",
            )
            db.add(m)
            db.flush()
            role = MissionRole(mission_id=m.id, role_name="Coordinator", people_needed=1)
            db.add(role)
            db.flush()
            app = Application(mission_role_id=role.id, volunteer_id=kabir.id, status="confirmed", assignment_type="primary")
            db.add(app)
            db.flush()
            db.add(Attendance(
                mission_id=m.id,
                volunteer_id=kabir.id,
                assignment_id=app.id,
                status="verified",
                check_in_time=on_time_utc,
                total_duration_minutes=180,
            ))
            # Even if org gives 1-star punctuality_rating subjectively, objective check-in was +2 min -> still 20.0/20
            db.add(OrganisationFeedback(
                mission_id=m.id,
                org_id=org.id,
                volunteer_id=kabir.id,
                application_id=app.id,
                overall_rating=1,
                punctuality_rating=1,
                task_completion_rating=1,
                communication_rating=1,
                teamwork_rating=1,
                responsibility_rating=1,
            ))
            db.commit()

            rel = calculate_volunteer_reliability(db, kabir.id)
            self.assertEqual(rel["factors"]["punctuality"], 20.0)
            self.assertEqual(rel["reliability_score"], 95.0)  # 40 + 20 + 20 (neutral no tasks) + 15

    def test_06_confirmation_deadline_processor(self):
        """Verify POST /api/admin/confirmations/process-expired releases vacancy, activates backup once, respects capacity, and restricts access."""
        org_tok = self._login("org@sevapath.org")
        aarav_tok = self._login("aarav@example.com")
        priya_tok = self._login("priya@example.com")
        admin_tok = self._login(ADMIN_EMAIL, ADMIN_PASSWORD)

        # Unauthorized callers must be rejected
        self.assertEqual(self.client.post("/api/admin/confirmations/process-expired").status_code, 401)
        self.assertEqual(
            self.client.post("/api/admin/confirmations/process-expired", headers=self._h(aarav_tok)).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/admin/confirmations/process-expired", headers=self._h(org_tok)).status_code,
            403,
        )

        # Seed a mission with an expired confirmation_deadline, 1 awaiting primary (Aarav) and 1 standby backup (Priya)
        with SessionLocal() as db:
            org = db.query(OrganisationProfile).first()
            aarav = db.query(VolunteerProfile).filter(VolunteerProfile.name == "Aarav Sharma").first()
            priya = db.query(VolunteerProfile).filter(VolunteerProfile.name == "Priya Verma").first()
            past_dl = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
            m = Mission(
                org_id=org.id,
                title="Expired Confirmation Test Mission",
                cause="Food Relief",
                date=upcoming_sunday(),
                start_time="09:00",
                end_time="13:00",
                time_slot="Morning (09:00 - 13:00)",
                confirmation_deadline=past_dl,
                location_lat=26.8467,
                location_lng=80.9462,
                neighbourhood_name="Hazratganj",
                status="recruiting",
            )
            db.add(m)
            db.flush()
            role = MissionRole(mission_id=m.id, role_name="Packer", people_needed=1, beginner_friendly=True)
            db.add(role)
            db.flush()
            app_primary = Application(
                mission_role_id=role.id,
                volunteer_id=aarav.id,
                status="awaiting_confirmation",
                assignment_type="primary",
                match_score=85.0,
            )
            app_backup = Application(
                mission_role_id=role.id,
                volunteer_id=priya.id,
                status="standby",
                assignment_type="backup",
                match_score=80.0,
            )
            db.add_all([app_primary, app_backup])
            db.commit()
            primary_id = app_primary.id
            backup_id = app_backup.id
            role_id = role.id

        # First processor run replaces expired primary and offers replacement to standby backup
        r1 = self.client.post("/api/admin/confirmations/process-expired", headers=self._h(admin_tok))
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertEqual(r1.json()["expired_replaced"], 1)

        # Second processor run is idempotent and creates no duplicate offers
        r2 = self.client.post("/api/admin/confirmations/process-expired", headers=self._h(admin_tok))
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(r2.json()["expired_replaced"], 0)

        with SessionLocal() as db:
            p_after = db.query(Application).filter(Application.id == primary_id).first()
            b_after = db.query(Application).filter(Application.id == backup_id).first()
            self.assertEqual(p_after.status, "declined")
            self.assertEqual(b_after.status, "replacement_offered")

        # Backup accepts replacement -> becomes confirmed primary within role capacity (1/1)
        r_acc = self.client.post(
            f"/api/volunteer/assignments/{backup_id}/accept",
            headers=self._h(priya_tok),
        )
        self.assertEqual(r_acc.status_code, 200, r_acc.text)

        with SessionLocal() as db:
            confirmed_primaries = (
                db.query(Application)
                .filter(
                    Application.mission_role_id == role_id,
                    Application.assignment_type == "primary",
                    Application.status == "confirmed",
                )
                .count()
            )
            self.assertEqual(confirmed_primaries, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
