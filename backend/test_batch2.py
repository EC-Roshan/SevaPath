import os
import tempfile
import datetime
import unittest
from unittest.mock import patch, MagicMock

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"
os.environ["GEMINI_API_KEY"] = ""
os.environ["SMS_ENABLED"] = "false"
os.environ["SMS_MODE"] = "demo"

from fastapi.testclient import TestClient
from main import app
from config import ADMIN_EMAIL, ADMIN_PASSWORD
import config


def upcoming_sunday() -> str:
    today = datetime.date.today()
    days_ahead = 6 - today.weekday()
    if days_ahead <= 0:
        days_ahead += 7
    return (today + datetime.timedelta(days=days_ahead)).isoformat()


class Batch2IntegrationTests(unittest.TestCase):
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

    def test_01_full_batch2_integrated_workflow(self):
        # 1. Verified NGO creates and publishes "Weekend Community Food Distribution Drive"
        org_token = self._login("org@sevapath.org")
        sunday = upcoming_sunday()
        r_create = self.client.post(
            "/api/missions",
            json={
                "title": "Weekend Community Food Distribution Drive",
                "description": "Prepare and distribute 300 meal kits in Hazratganj",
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
                        "role_name": "Meal Packing Volunteer",
                        "required_skills": ["Packaging"],
                        "responsibilities": "Pack meal kits hygienically",
                        "people_needed": 2,
                        "beginner_friendly": True,
                    }
                ],
            },
            headers=self._h(org_token),
        )
        self.assertEqual(r_create.status_code, 200, r_create.text)
        mission = r_create.json()
        mission_id = mission["id"]
        role_id = mission["roles"][0]["id"]

        # 2 & 3. Eligible volunteers receive recommendations & apply (Aarav beginner, Vikram some, Dr. Neha experienced)
        aarav_tok = self._login("aarav@example.com")
        vikram_tok = self._login("vikram@example.com")
        neha_tok = self._login("neha@example.com")

        for tok in (aarav_tok, vikram_tok, neha_tok):
            recs = self.client.get("/api/volunteer/recommendations", headers=self._h(tok))
            self.assertEqual(recs.status_code, 200)
            self.assertTrue(any(r["mission_id"] == mission_id for r in recs.json()))
            ap = self.client.post(
                "/api/applications/apply",
                json={"mission_role_id": role_id},
                headers=self._h(tok),
            )
            self.assertEqual(ap.status_code, 200, ap.text)

        # 4 & 5. NGO generates suggested team, saves it, and finalizes (sends actionable invitations)
        r_sugg = self.client.post(f"/api/missions/{mission_id}/team/suggest", headers=self._h(org_token))
        self.assertEqual(r_sugg.status_code, 200, r_sugg.text)
        sugg = r_sugg.json()
        self.assertEqual(len(sugg["primary_team"]), 2)
        self.assertGreaterEqual(len(sugg["backup_team"]), 1)

        members_payload = [
            {
                "mission_role_id": m["mission_role_id"],
                "volunteer_id": m["volunteer_id"],
                "assignment_type": "primary",
                "is_leader": m["is_leader"],
                "mentor_volunteer_id": m["mentor_volunteer_id"],
                "match_score": m["match_score"],
                "recommendation_reason": m["recommendation_reason"],
            }
            for m in sugg["primary_team"]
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
            for m in sugg["backup_team"]
        ]
        r_save = self.client.put(
            f"/api/missions/{mission_id}/team",
            json={"leader_volunteer_id": sugg["leader_volunteer_id"], "members": members_payload},
            headers=self._h(org_token),
        )
        self.assertEqual(r_save.status_code, 200, r_save.text)

        r_fin = self.client.post(f"/api/missions/{mission_id}/team/finalize", headers=self._h(org_token))
        self.assertEqual(r_fin.status_code, 200, r_fin.text)

        # 6 & 7. Volunteers receive in-app notifications & SMS demo logs are recorded
        r_notifs = self.client.get("/api/notifications", headers=self._h(aarav_tok))
        self.assertEqual(r_notifs.status_code, 200)
        self.assertTrue(any(n["related_mission_id"] == mission_id for n in r_notifs.json()))

        # Privacy check: Aarav cannot mark another user's notification
        org_notifs = self.client.get("/api/notifications", headers=self._h(org_token)).json()
        if org_notifs:
            r_priv = self.client.patch(
                f"/api/notifications/{org_notifs[0]['id']}/read",
                headers=self._h(aarav_tok),
            )
            self.assertEqual(r_priv.status_code, 403)

        admin_tok = self._login(ADMIN_EMAIL, ADMIN_PASSWORD)
        sms_dash = self.client.get("/api/admin/notifications-sms", headers=self._h(admin_tok)).json()
        self.assertEqual(sms_dash["sms_mode"], "demo")
        self.assertGreater(sms_dash["simulated_sms_count"], 0)

        # 8 & 9. Primary volunteers accept (idempotent), backup confirms standby
        primary_vols = sugg["primary_team"]
        backup_vols = sugg["backup_team"]
        email_by_name = {
            "Aarav Sharma": aarav_tok,
            "Vikram Malhotra": vikram_tok,
            "Kabir Khan": self._login("kabir@example.com"),
            "Dr. Neha Saxena": neha_tok,
            "Rohan Gupta": self._login("rohan@example.com"),
            "Ananya Singh": self._login("ananya@example.com"),
            "Priya Verma": self._login("priya@example.com"),
            "Meera Iyer": self._login("meera@example.com"),
        }

        primary_tokens = []
        primary_app_ids = []
        for pm in primary_vols:
            tok = email_by_name[pm["volunteer_name"]]
            my_m = self.client.get("/api/volunteer/my-missions", headers=self._h(tok)).json()
            app_obj = next(x for x in my_m if x["mission_id"] == mission_id)
            r_acc = self.client.post(
                f"/api/volunteer/assignments/{app_obj['application_id']}/accept",
                headers=self._h(tok),
            )
            self.assertEqual(r_acc.status_code, 200, r_acc.text)
            self.assertEqual(r_acc.json()["status"], "confirmed")
            # Idempotent repeat call
            r_acc2 = self.client.post(
                f"/api/volunteer/assignments/{app_obj['application_id']}/accept",
                headers=self._h(tok),
            )
            self.assertEqual(r_acc2.status_code, 200)
            primary_tokens.append((pm["volunteer_id"], pm["volunteer_name"], tok, app_obj["application_id"]))
            primary_app_ids.append(app_obj["application_id"])

        bk_first = backup_vols[0]
        bk_tok = email_by_name[bk_first["volunteer_name"]]
        bk_my = self.client.get("/api/volunteer/my-missions", headers=self._h(bk_tok)).json()
        bk_app = next(x for x in bk_my if x["mission_id"] == mission_id)
        r_bk_acc = self.client.post(
            f"/api/volunteer/assignments/{bk_app['application_id']}/accept",
            headers=self._h(bk_tok),
        )
        self.assertEqual(r_bk_acc.status_code, 200)
        self.assertEqual(r_bk_acc.json()["status"], "standby")

        # 10, 11, 12. Beginner receives training, mentor supports beginner, beginner completes training
        beginner_tuple = next((p for p in primary_tokens if p[1] == "Aarav Sharma"), primary_tokens[0])
        beg_id, beg_name, beg_tok, beg_app_id = beginner_tuple
        exp_tuple = next(p for p in primary_tokens if p[0] != beg_id)
        exp_id, exp_name, exp_tok, exp_app_id = exp_tuple

        r_mod = self.client.post(
            "/api/organisation/training-modules",
            json={
                "mission_id": mission_id,
                "mission_role_id": role_id,
                "title": "Food Packaging & Hygiene Orientation",
                "description": "Hygienic meal packing guidelines",
                "estimated_minutes": 15,
                "is_required": True,
                "instructions": "Wear gloves and seal meal boxes.",
                "checklist_steps": ["Wear gloves", "Seal boxes"],
                "knowledge_check": [
                    {"question": "Wear gloves?", "options": ["Yes", "No"], "correct_index": 0}
                ],
            },
            headers=self._h(org_token),
        )
        self.assertEqual(r_mod.status_code, 200, r_mod.text)
        mod_id = r_mod.json()["id"]

        r_asg = self.client.post(
            f"/api/organisation/training-modules/{mod_id}/assign",
            json={"volunteer_ids": [beg_id], "mission_id": mission_id, "mission_role_id": role_id},
            headers=self._h(org_token),
        )
        self.assertEqual(r_asg.status_code, 200)

        # Assign mentor explicitly & test mentor/beginner flow
        self.client.post(
            "/api/organisation/mentoring",
            json={"mission_id": mission_id, "mission_role_id": role_id, "mentor_volunteer_id": exp_id, "beginner_volunteer_id": beg_id},
            headers=self._h(org_token),
        )

        # Mission cannot transition to 'ready' while beginner hasn't completed required training & mentoring
        self.client.patch(f"/api/missions/{mission_id}/status", json={"status": "preparing"}, headers=self._h(org_token))
        r_ready_fail = self.client.patch(
            f"/api/missions/{mission_id}/status", json={"status": "ready"}, headers=self._h(org_token)
        )
        self.assertEqual(r_ready_fail.status_code, 400)

        # Beginner completes training
        t_list = self.client.get("/api/volunteer/training", headers=self._h(beg_tok)).json()
        t_item = next(x for x in t_list if x["module_id"] == mod_id)
        r_t_done = self.client.patch(
            f"/api/volunteer/training/{t_item['assignment_id']}/progress",
            json={"status": "completed", "completed_steps": [0, 1], "quiz_answers": [0]},
            headers=self._h(beg_tok),
        )
        self.assertEqual(r_t_done.status_code, 200, r_t_done.text)

        # Mentor completes mentoring session
        m_list = self.client.get("/api/volunteer/mentoring", headers=self._h(exp_tok)).json()["as_mentor"]
        m_sess = next(x for x in m_list if x["mission_id"] == mission_id and x["beginner_volunteer_id"] == beg_id)
        r_m_done = self.client.patch(
            f"/api/volunteer/mentoring/{m_sess['id']}",
            json={"status": "completed", "guidance_notes": "Great readiness!"},
            headers=self._h(exp_tok),
        )
        self.assertEqual(r_m_done.status_code, 200)

        # 13, 14, 15, 16. One primary volunteer cancels -> Backup selected & offered -> Backup accepts
        r_cancel = self.client.post(
            f"/api/volunteer/assignments/{exp_app_id}/cancel",
            json={"reason": "Family emergency"},
            headers=self._h(exp_tok),
        )
        self.assertEqual(r_cancel.status_code, 200, r_cancel.text)
        self.assertTrue(r_cancel.json()["backup_activation"]["activated"])

        # Backup accepts replacement offer
        bk_my2 = self.client.get("/api/volunteer/my-missions", headers=self._h(bk_tok)).json()
        bk_app2 = next(x for x in bk_my2 if x["mission_id"] == mission_id)
        self.assertEqual(bk_app2["status"], "replacement_offered")
        r_rep_acc = self.client.post(
            f"/api/volunteer/assignments/{bk_app2['application_id']}/accept",
            headers=self._h(bk_tok),
        )
        self.assertEqual(r_rep_acc.status_code, 200, r_rep_acc.text)
        self.assertEqual(r_rep_acc.json()["status"], "confirmed")
        self.assertEqual(r_rep_acc.json()["assignment_type"], "primary")

        # 17 & 18. Mission transitions to Ready -> In Progress
        r_ready_ok = self.client.patch(
            f"/api/missions/{mission_id}/status", json={"status": "ready"}, headers=self._h(org_token)
        )
        self.assertEqual(r_ready_ok.status_code, 200, r_ready_ok.text)
        r_prog = self.client.patch(
            f"/api/missions/{mission_id}/status", json={"status": "in_progress"}, headers=self._h(org_token)
        )
        self.assertEqual(r_prog.status_code, 200, r_prog.text)

        # Check-in blocked before mission date unless demo override enabled
        r_ci_blocked = self.client.post(
            f"/api/volunteer/assignments/{beg_app_id}/check-in",
            headers=self._h(beg_tok),
        )
        self.assertEqual(r_ci_blocked.status_code, 400)

        # Enable per-mission demo timing override for live prototype demonstration
        self.client.patch(
            f"/api/missions/{mission_id}/demo-attendance-override?enabled=true",
            headers=self._h(org_token),
        )

        # 19, 20, 21. Volunteers check in, complete assigned task, and check out
        r_task = self.client.post(
            f"/api/missions/{mission_id}/tasks",
            json={
                "mission_role_id": role_id,
                "title": "Assemble 100 Meal Kits",
                "priority": "high",
                "assigned_volunteer_ids": [beg_id],
            },
            headers=self._h(org_token),
        )
        self.assertEqual(r_task.status_code, 200)
        task_id = r_task.json()["task_id"]

        for tok, app_id in [(beg_tok, beg_app_id), (bk_tok, bk_app2["application_id"])]:
            ci = self.client.post(f"/api/volunteer/assignments/{app_id}/check-in", headers=self._h(tok))
            self.assertEqual(ci.status_code, 200, ci.text)

        # Duplicate check-in blocked
        ci_dup = self.client.post(f"/api/volunteer/assignments/{beg_app_id}/check-in", headers=self._h(beg_tok))
        self.assertEqual(ci_dup.status_code, 409)

        # Beginner starts and completes task
        active_m = self.client.get("/api/volunteer/active-mission", headers=self._h(beg_tok)).json()
        ta_id = active_m[0]["tasks"][0]["task_assignment_id"]
        self.client.patch(f"/api/volunteer/task-assignments/{ta_id}", json={"status": "in_progress"}, headers=self._h(beg_tok))
        self.client.patch(
            f"/api/volunteer/task-assignments/{ta_id}",
            json={"status": "completed", "completion_note": "All 100 kits packed"},
            headers=self._h(beg_tok),
        )

        for tok, app_id in [(beg_tok, beg_app_id), (bk_tok, bk_app2["application_id"])]:
            co = self.client.post(f"/api/volunteer/assignments/{app_id}/check-out", headers=self._h(tok))
            self.assertEqual(co.status_code, 200, co.text)

        # 22 & 23. Org cannot complete before verifying attendance & tasks
        r_comp_fail = self.client.post(f"/api/missions/{mission_id}/complete", headers=self._h(org_token))
        self.assertEqual(r_comp_fail.status_code, 400)

        md = self.client.get(f"/api/missions/{mission_id}/mission-day", headers=self._h(org_token)).json()
        for cp in md["confirmed_primary"]:
            self.client.patch(
                f"/api/organisation/attendance/{cp['attendance_id']}",
                json={"status": "verified"},
                headers=self._h(org_token),
            )
        self.client.patch(
            f"/api/organisation/tasks/{task_id}/resolve",
            json={"status": "verified"},
            headers=self._h(org_token),
        )

        r_comp_ok = self.client.post(
            f"/api/missions/{mission_id}/complete",
            json={"completion_notes": "Mission executed cleanly."},
            headers=self._h(org_token),
        )
        self.assertEqual(r_comp_ok.status_code, 200, r_comp_ok.text)
        self.assertEqual(r_comp_ok.json()["status"], "completed")

        # Reminder processor idempotency
        r_rem1 = self.client.post("/api/admin/reminders/process?hours_ahead=240", headers=self._h(admin_tok))
        self.assertEqual(r_rem1.status_code, 200)
        r_rem2 = self.client.post("/api/admin/reminders/process?hours_ahead=240", headers=self._h(admin_tok))
        self.assertEqual(r_rem2.json()["reminders_sent"], 0)

    def test_02_twilio_live_mock_and_failure_resilience(self):
        from database import SessionLocal
        from models import User
        from sms_service import dispatch_sms

        orig_enabled = config.SMS_ENABLED
        orig_mode = config.SMS_MODE
        orig_sid = config.TWILIO_ACCOUNT_SID
        orig_tok = config.TWILIO_AUTH_TOKEN
        orig_from = config.TWILIO_PHONE_NUMBER
        orig_allow = list(config.SMS_ALLOWED_RECIPIENTS)

        try:
            config.SMS_ENABLED = True
            config.SMS_MODE = "live"
            config.TWILIO_ACCOUNT_SID = "AC_TEST_SID"
            config.TWILIO_AUTH_TOKEN = "TEST_TOKEN"
            config.TWILIO_PHONE_NUMBER = "+15005550006"
            config.SMS_ALLOWED_RECIPIENTS = ["+919876543210"]

            with SessionLocal() as db:
                user = db.query(User).first()
                mock_client = MagicMock()
                mock_client.messages.create.return_value = MagicMock(sid="SM_MOCK_12345")

                with patch("twilio.rest.Client", return_value=mock_client):
                    log = dispatch_sms(
                        db=db,
                        recipient_user=user,
                        raw_phone="9876543210",
                        country_code="+91",
                        sms_consent=True,
                        event_type="mission_invitation",
                        message_body="SevaPath Test",
                    )
                    self.assertEqual(log.delivery_status, "provider_accepted")
                    self.assertEqual(log.provider_message_id, "SM_MOCK_12345")

                # Simulate Twilio API failure -> must NOT raise and must log 'failed'
                mock_fail = MagicMock()
                mock_fail.messages.create.side_effect = RuntimeError("Twilio 503 unavailable")
                with patch("twilio.rest.Client", return_value=mock_fail):
                    log_fail = dispatch_sms(
                        db=db,
                        recipient_user=user,
                        raw_phone="9876543210",
                        country_code="+91",
                        sms_consent=True,
                        event_type="mission_invitation",
                        message_body="SevaPath Failure Resilience Test",
                    )
                    self.assertEqual(log_fail.delivery_status, "failed")
                    self.assertIn("Twilio 503", log_fail.error_description)
                db.commit()
        finally:
            config.SMS_ENABLED = orig_enabled
            config.SMS_MODE = orig_mode
            config.TWILIO_ACCOUNT_SID = orig_sid
            config.TWILIO_AUTH_TOKEN = orig_tok
            config.TWILIO_PHONE_NUMBER = orig_from
            config.SMS_ALLOWED_RECIPIENTS = orig_allow


if __name__ == "__main__":
    unittest.main(verbosity=2)
