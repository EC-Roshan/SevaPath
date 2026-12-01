import os
import sys
import tempfile
import datetime
import unittest

# Configure an isolated temporary SQLite database before importing app modules
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["GEMINI_API_KEY"] = ""  # Force deterministic fallback in unit tests

from fastapi.testclient import TestClient
from main import app
from config import ADMIN_EMAIL, ADMIN_PASSWORD
from matching import calculate_match_score


def upcoming_date(days_ahead: int = 7) -> str:
    return (datetime.date.today() + datetime.timedelta(days=days_ahead)).isoformat()


def upcoming_sunday() -> str:
    today = datetime.date.today()
    days_ahead = 6 - today.weekday()
    if days_ahead <= 0:
        days_ahead += 7
    return (today + datetime.timedelta(days=days_ahead)).isoformat()


class Batch1IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        try:
            os.unlink(_tmp_db.name)
        except Exception:
            pass

    def _auth_header(self, token: str):
        return {"Authorization": f"Bearer {token}"}

    def test_01_availability_matching_time_and_duration(self):
        mission_sunday = upcoming_sunday()
        vol_morning_only = {
            "name": "Priya",
            "skills": ["Packaging"],
            "interests": ["Food Relief"],
            "experience_level": "beginner",
            "availability": {"days": ["Sunday"], "hours": ["Morning"]},
            "location_lat": 26.8467,
            "location_lng": 80.9462,
            "max_distance_km": 10.0,
            "willingness_to_learn": True,
        }
        role = {"role_name": "Helper", "required_skills": ["Packaging"], "beginner_friendly": True}

        # Matches Morning (09:00 - 13:00)
        m_morning = {
            "cause": "Food Relief",
            "date": mission_sunday,
            "time_slot": "Morning (09:00 - 13:00)",
            "start_time": "09:00",
            "end_time": "13:00",
            "location_lat": 26.8467,
            "location_lng": 80.9462,
        }
        res_ok = calculate_match_score(vol_morning_only, m_morning, role)
        self.assertTrue(res_ok["is_eligible"])

        # Rejects Afternoon
        m_afternoon = {
            "cause": "Food Relief",
            "date": mission_sunday,
            "time_slot": "Afternoon (14:00 - 17:00)",
            "start_time": "14:00",
            "end_time": "17:00",
            "location_lat": 26.8467,
            "location_lng": 80.9462,
        }
        res_bad_slot = calculate_match_score(vol_morning_only, m_afternoon, role)
        self.assertFalse(res_bad_slot["is_eligible"])
        self.assertEqual(res_bad_slot["total_score"], 0.0)
        self.assertEqual(res_bad_slot["ineligibility_reason"], "Unavailable for mission time slot")

        # Rejects full-day duration (09:00 - 16:00) for morning-only volunteer
        m_full_day = {
            "cause": "Food Relief",
            "date": mission_sunday,
            "time_slot": "Full Day (09:00 - 16:00)",
            "start_time": "09:00",
            "end_time": "16:00",
            "location_lat": 26.8467,
            "location_lng": 80.9462,
        }
        res_bad_dur = calculate_match_score(vol_morning_only, m_full_day, role)
        self.assertFalse(res_bad_dur["is_eligible"])

        # Accepts full-day duration when volunteer has Morning + Afternoon
        vol_both = dict(vol_morning_only)
        vol_both["availability"] = {"days": ["Sunday"], "hours": ["Morning", "Afternoon"]}
        res_both = calculate_match_score(vol_both, m_full_day, role)
        self.assertTrue(res_both["is_eligible"])

    def test_02_integrated_admin_ngo_verification_mission_matching_and_team_composer(self):
        # 1. Public signup as admin must fail
        r_admin_signup = self.client.post("/api/auth/signup", json={
            "email": "fakeadmin@example.com",
            "password": "Password123!",
            "role": "admin",
        })
        self.assertEqual(r_admin_signup.status_code, 400)

        # 2. Admin logs in
        r_admin_login = self.client.post("/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
        })
        self.assertEqual(r_admin_login.status_code, 200, r_admin_login.text)
        admin_token = r_admin_login.json()["access_token"]

        # 3. NGO registers
        r_ngo_signup = self.client.post("/api/auth/signup", json={
            "email": "hope@ngo.org",
            "password": "Password123!",
            "role": "organisation",
            "org_name": "Hope Foundation Lucknow",
            "contact": "+91-9988776655",
            "location_city": "Lucknow",
            "description": "Community education and food aid",
        })
        self.assertEqual(r_ngo_signup.status_code, 200, r_ngo_signup.text)
        ngo_token = r_ngo_signup.json()["access_token"]

        # Non-admin cannot access admin endpoints
        r_forbid = self.client.get("/api/admin/overview", headers=self._auth_header(ngo_token))
        self.assertEqual(r_forbid.status_code, 403)

        # Unverified NGO cannot publish mission, but can save draft
        sunday = upcoming_sunday()
        mission_payload = {
            "title": "Sunday Meal Drive",
            "description": "Distribute warm meals",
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
                    "role_name": "Meal Packer",
                    "required_skills": ["Packaging"],
                    "people_needed": 1,
                    "beginner_friendly": True,
                },
                {
                    "role_name": "Logistics Lead",
                    "required_skills": ["Driving"],
                    "people_needed": 1,
                    "beginner_friendly": False,
                },
            ],
        }
        r_unverified_pub = self.client.post(
            "/api/missions", json=mission_payload, headers=self._auth_header(ngo_token)
        )
        self.assertEqual(r_unverified_pub.status_code, 403)

        draft_payload = dict(mission_payload, status="draft")
        r_draft = self.client.post(
            "/api/missions", json=draft_payload, headers=self._auth_header(ngo_token)
        )
        self.assertEqual(r_draft.status_code, 200, r_draft.text)
        draft_id = r_draft.json()["id"]

        # 4. NGO uploads verification certificate & submits (with DARPAN ID - must remain pending)
        r_upload = self.client.post(
            "/api/organisation/verification/documents",
            data={"doc_type": "registration_certificate"},
            files={"file": ("reg_cert.pdf", b"%PDF-1.4 synthetic certificate", "application/pdf")},
            headers=self._auth_header(ngo_token),
        )
        self.assertEqual(r_upload.status_code, 200, r_upload.text)

        r_ver_submit = self.client.post(
            "/api/organisation/verification",
            json={
                "org_name": "Hope Foundation Lucknow",
                "registration_number": "UP/LKO/2025/1122",
                "darpan_id": "UP/2025/0998877",
                "org_type": "Trust",
                "official_email": "hope@ngo.org",
                "contact": "+91-9988776655",
                "registered_address": "10 Hazratganj, Lucknow",
                "description": "Community education and food aid",
            },
            headers=self._auth_header(ngo_token),
        )
        self.assertEqual(r_ver_submit.status_code, 200, r_ver_submit.text)
        self.assertEqual(r_ver_submit.json()["verification_status"], "pending")

        # 5. Admin views orgs, rejects once with reason, NGO resubmits, Admin verifies
        r_orgs = self.client.get("/api/admin/organisations", headers=self._auth_header(admin_token))
        self.assertEqual(r_orgs.status_code, 200)
        hope_org = next(o for o in r_orgs.json() if o["email"] == "hope@ngo.org")

        r_reject = self.client.patch(
            f"/api/admin/verifications/{hope_org['id']}/decision",
            json={"decision": "rejected", "rejection_reason": "Address pin code missing"},
            headers=self._auth_header(admin_token),
        )
        self.assertEqual(r_reject.status_code, 200)

        r_resubmit = self.client.post(
            "/api/organisation/verification",
            json={
                "org_name": "Hope Foundation Lucknow",
                "registration_number": "UP/LKO/2025/1122",
                "darpan_id": "UP/2025/0998877",
                "org_type": "Trust",
                "official_email": "hope@ngo.org",
                "contact": "+91-9988776655",
                "registered_address": "10 Hazratganj, Lucknow 226001",
                "description": "Community education and food aid",
            },
            headers=self._auth_header(ngo_token),
        )
        self.assertEqual(r_resubmit.status_code, 200)

        r_approve = self.client.patch(
            f"/api/admin/verifications/{hope_org['id']}/decision",
            json={"decision": "verified"},
            headers=self._auth_header(admin_token),
        )
        self.assertEqual(r_approve.status_code, 200)

        # 6. Test AI Builder fallback flag & AI review requirement
        r_ai = self.client.post(
            "/api/missions/ai-parse",
            json={"prompt": "Need 5 volunteers for food relief on Sunday morning"},
            headers=self._auth_header(ngo_token),
        )
        self.assertEqual(r_ai.status_code, 200)
        self.assertEqual(r_ai.json()["ai_source"], "fallback")
        self.assertFalse(r_ai.json()["ai_generated"])

        # AI-generated mission without ai_reviewed=True cannot publish
        ai_unreviewed = dict(mission_payload, ai_generated=True, ai_reviewed=False)
        r_ai_block = self.client.post(
            "/api/missions", json=ai_unreviewed, headers=self._auth_header(ngo_token)
        )
        self.assertEqual(r_ai_block.status_code, 400)

        # 7. Publish the draft mission now that NGO is verified
        r_pub = self.client.post(
            f"/api/missions/{draft_id}/publish", headers=self._auth_header(ngo_token)
        )
        self.assertEqual(r_pub.status_code, 200, r_pub.text)
        self.assertEqual(r_pub.json()["status"], "recruiting")
        roles = r_pub.json()["roles"]
        packer_role_id = roles[0]["id"]

        # 8. Login as eligible volunteer (Aarav) and create an ineligible volunteer (Delhi)
        r_aarav = self.client.post("/api/auth/login", json={
            "email": "aarav@example.com",
            "password": "Password123!",
        })
        self.assertEqual(r_aarav.status_code, 200)
        aarav_token = r_aarav.json()["access_token"]

        r_far_vol = self.client.post("/api/auth/signup", json={
            "email": "farvol@example.com",
            "password": "Password123!",
            "role": "volunteer",
            "name": "Far Volunteer",
            "location_lat": 28.6139,
            "location_lng": 77.2090,
            "max_distance_km": 5.0,
            "availability": {"days": ["Sunday"], "hours": ["Morning"]},
        })
        self.assertEqual(r_far_vol.status_code, 200)
        far_token = r_far_vol.json()["access_token"]

        # Ineligible volunteer cannot apply
        r_bad_apply = self.client.post(
            "/api/applications/apply",
            json={"mission_role_id": packer_role_id},
            headers=self._auth_header(far_token),
        )
        self.assertEqual(r_bad_apply.status_code, 400)

        # Eligible volunteer receives recommendations (excluding past missions!)
        r_recs = self.client.get(
            "/api/volunteer/recommendations", headers=self._auth_header(aarav_token)
        )
        self.assertEqual(r_recs.status_code, 200)
        self.assertTrue(any(r["mission_id"] == draft_id for r in r_recs.json()))

        # Eligible volunteer applies once; duplicate is blocked
        r_apply1 = self.client.post(
            "/api/applications/apply",
            json={"mission_role_id": packer_role_id},
            headers=self._auth_header(aarav_token),
        )
        self.assertEqual(r_apply1.status_code, 200, r_apply1.text)

        r_apply_dup = self.client.post(
            "/api/applications/apply",
            json={"mission_role_id": packer_role_id},
            headers=self._auth_header(aarav_token),
        )
        self.assertEqual(r_apply_dup.status_code, 409)

        # 9. Test capacity limit & scheduling conflict
        # Login as Vikram and apply to Meal Packer too, then select Aarav as Primary (capacity=1), Vikram as Primary must fail
        r_vikram = self.client.post("/api/auth/login", json={
            "email": "vikram@example.com",
            "password": "Password123!",
        })
        vikram_token = r_vikram.json()["access_token"]
        self.client.post(
            "/api/applications/apply",
            json={"mission_role_id": packer_role_id},
            headers=self._auth_header(vikram_token),
        )

        r_apps = self.client.get(
            f"/api/missions/{draft_id}/applicants", headers=self._auth_header(ngo_token)
        )
        self.assertEqual(r_apps.status_code, 200)
        packer_apps = r_apps.json()["roles"][0]["applicants"]
        aarav_app_id = next(a["application_id"] for a in packer_apps if a["name"] == "Aarav Sharma")
        vikram_app_id = next(a["application_id"] for a in packer_apps if a["name"] == "Vikram Malhotra")

        r_sel_aarav = self.client.patch(
            f"/api/applications/{aarav_app_id}/status",
            json={"status": "selected_primary"},
            headers=self._auth_header(ngo_token),
        )
        self.assertEqual(r_sel_aarav.status_code, 200)

        r_sel_vikram_fail = self.client.patch(
            f"/api/applications/{vikram_app_id}/status",
            json={"status": "selected_primary"},
            headers=self._auth_header(ngo_token),
        )
        self.assertEqual(r_sel_vikram_fail.status_code, 400)

        # Backup selection succeeds
        r_sel_vikram_backup = self.client.patch(
            f"/api/applications/{vikram_app_id}/status",
            json={"status": "selected_backup"},
            headers=self._auth_header(ngo_token),
        )
        self.assertEqual(r_sel_vikram_backup.status_code, 200)

        # 10. Smart Team Composer: suggest & save
        r_suggest = self.client.post(
            f"/api/missions/{draft_id}/team/suggest", headers=self._auth_header(ngo_token)
        )
        self.assertEqual(r_suggest.status_code, 200, r_suggest.text)
        team_sugg = r_suggest.json()
        self.assertGreaterEqual(team_sugg["assigned_primary_count"], 1)
        self.assertIsNotNone(team_sugg["leader_volunteer_id"])

        save_members = [
            {
                "mission_role_id": m["mission_role_id"],
                "volunteer_id": m["volunteer_id"],
                "assignment_type": "primary",
                "is_leader": m["is_leader"],
                "mentor_volunteer_id": m["mentor_volunteer_id"],
                "match_score": m["match_score"],
                "recommendation_reason": m["recommendation_reason"],
            }
            for m in team_sugg["primary_team"]
        ] + [
            {
                "mission_role_id": m["mission_role_id"],
                "volunteer_id": m["volunteer_id"],
                "assignment_type": "backup",
                "is_leader": False,
                "mentor_volunteer_id": None,
                "match_score": m["match_score"],
                "recommendation_reason": m["recommendation_reason"],
            }
            for m in team_sugg["backup_team"]
        ]

        r_save_team = self.client.put(
            f"/api/missions/{draft_id}/team",
            json={"leader_volunteer_id": team_sugg["leader_volunteer_id"], "notes": "Batch 1 test", "members": save_members},
            headers=self._auth_header(ngo_token),
        )
        self.assertEqual(r_save_team.status_code, 200, r_save_team.text)

        r_get_team = self.client.get(
            f"/api/missions/{draft_id}/team", headers=self._auth_header(ngo_token)
        )
        self.assertEqual(r_get_team.status_code, 200)
        self.assertTrue(r_get_team.json()["exists"])

        # 11. Mission Lifecycle: cannot jump straight to completed or complete future mission
        r_bad_trans = self.client.patch(
            f"/api/missions/{draft_id}/status",
            json={"status": "completed"},
            headers=self._auth_header(ngo_token),
        )
        self.assertEqual(r_bad_trans.status_code, 400)

        # 12. Admin overview reflects real DB counts
        r_ov = self.client.get("/api/admin/overview", headers=self._auth_header(admin_token))
        self.assertEqual(r_ov.status_code, 200)
        self.assertGreaterEqual(r_ov.json()["verified_organisations"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
