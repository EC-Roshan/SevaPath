# SevaPath — Academic Prototype Demonstration Guide

**Vision:** *From Willingness to Impact*  
**Lifecycle:** `Discover → Match → Prepare → Participate → Grow → Impact`

---

## 1. System Requirements
- **OS:** Windows 10/11 (or macOS / Linux)
- **Python:** 3.11+ (with `venv`)
- **Node.js:** 18+ and `npm`
- **Database:** SQLite (`backend/sevapath.db`, zero external DB setup required)

---

## 2. Installation Instructions
### Backend
```powershell
cd backend
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Frontend
```powershell
cd frontend
npm install
```

---

## 3. Environment Configuration
Copy `.env.example` to `.env` in the project root (or `backend/.env`):
- **SMS Demo Mode (Default):** Keep `SMS_ENABLED=false` and `SMS_MODE=demo`. SMS events are logged as `simulated` in `sms_delivery_logs` with no external charges.
- **Off-Date Attendance Demo Override (Recommended for Live Demo):** Set `ALLOW_DEMO_ATTENDANCE_WINDOW=true` so check-in, check-out, and mission completion can be demonstrated immediately without waiting for a future mission date.
- **Optional Gemini AI:** Set `GEMINI_API_KEY=<your-key>` (uses `gemini-2.0-flash`). If omitted, deterministic fallbacks are used and clearly tagged as `fallback`.
- **Optional Live Twilio SMS:** Set `SMS_ENABLED=true`, `SMS_MODE=live`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER` (or `TWILIO_MESSAGING_SERVICE_SID`), and `SMS_ALLOWED_RECIPIENTS=+91...`. Never expose credentials to `frontend/`.

---

## 4. Startup Commands
### Backend (Terminal 1)
```powershell
cd backend
.\venv\Scripts\uvicorn.exe main:app --reload --host 127.0.0.1 --port 8000
```
### Frontend (Terminal 2)
```powershell
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```
Open `http://127.0.0.1:5173` in your browser.

---

## 5. Repeatable Demo Seed Command
Run once (or safely re-run — idempotent and preserves existing users and the 2 historical `2026-11-22` missions):
```powershell
cd backend
.\venv\Scripts\python.exe seed_demo_batch3.py
```
This adds clearly labelled synthetic records:
- **1 Pending NGO:** `pending_org@sevapath.org` (`Lucknow Care Collective (Demo Pending)`)
- **3 Historical Completed Missions (`[Demo History] ...`)** with verified attendance, verified tasks, two-way feedback, verified experience, achievements, and impact reports.
- **3 Upcoming Dynamic-Date Missions (`[Demo Upcoming] ...`)** with beginner-friendly and experienced roles, sample primary/backup assignments, and a published training module.

---

## 6. Synthetic Login Credentials
| Role | Email | Password | Notes |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@sevapath.org` | `AdminSevaPath123!` | Platform admin & NGO verifier |
| **Verified NGO** | `org@sevapath.org` | `Password123!` | Seva Relief Foundation (Lucknow) |
| **Pending NGO** | `pending_org@sevapath.org` | `Password123!` | Created by `seed_demo_batch3.py` |
| **Beginner Volunteer** | `aarav@example.com` | `Password123!` | Aarav Sharma (Hazratganj) |
| **Beginner Volunteer** | `priya@example.com` | `Password123!` | Priya Verma (Gomti Nagar, backup) |
| **Experienced Mentor** | `neha@example.com` | `Password123!` | Dr. Neha Saxena (established reliability) |
| **Some Experience** | `vikram@example.com` | `Password123!` | Vikram Malhotra |

---

## 7. Complete 21-Step Live Demonstration Sequence
1. **Admin Verifies an NGO:** Log in as Admin (`admin@sevapath.org`) → *NGO Verification* → approve `Lucknow Care Collective (Demo Pending)`.
2. **NGO Creates a Mission:** Log in as `org@sevapath.org` → *AI Mission Builder* → generate draft (Gemini or clearly labelled fallback) → review & publish.
3. **Explainable Recommendation:** Log in as `aarav@example.com` → view ranked recommendations, 100-pt breakdown, reliability badge, and explanation.
4. **Volunteer Applies:** Aarav applies to an eligible upcoming role.
5. **Smart Team Composer:** As `org@sevapath.org` → *Smart Team Composer* → generate suggested team.
6. **Primary & Backup Selection:** Select primary volunteers + standby backups and finalize team.
7. **Notifications & Simulated SMS:** Check Volunteer *Notifications* bell and Admin *SMS Delivery Logs* (`delivery_mode=demo`, `delivery_status=simulated`).
8. **Volunteer Confirms:** Aarav confirms participation in *My Missions*.
9. **Training & Mentoring:** Aarav completes the assigned training module/quiz; view mentoring pairing.
10. **Primary Volunteer Cancels:** Aarav cancels his confirmed primary assignment (with reason).
11. **Backup Activation:** System automatically offers the vacated primary slot to standby backup (`priya@example.com`).
12. **Backup Accepts Replacement:** Log in as `priya@example.com` → accept replacement offer.
13. **Mission Ready:** Organisation verifies readiness status (`ready`) and starts mission (*Mission Day* → *Start Mission*).
14. **Check-in & Tasks:** With `ALLOW_DEMO_ATTENDANCE_WINDOW=true`, confirmed volunteers check in and complete assigned tasks in *Active Mission*.
15. **Check-out:** Volunteers check out.
16. **Verify Attendance & Complete Mission:** Organisation verifies attendance, verifies tasks, and clicks *Complete Mission*.
17. **Two-Way Feedback:** Volunteer submits feedback for the NGO; Organisation submits evaluation for the volunteer.
18. **Verified Experience & Achievements:** Check Volunteer *My Growth* tab — verified hours, system-derived level, verified skills, and milestone badges update automatically.
19. **Community Impact Report:** Organisation submits impact metrics + AI/fallback narrative in *Impact & Reports*.
20. **Updated Growth & Impact Dashboards:** View Volunteer *My Impact* (plus printable contribution summary), Organisation *Impact*, and Admin *Platform Impact*.
21. **Future Matching Impact:** Open Volunteer *Discover* to see updated verified evidence & objective reliability reflected in future rankings.

---

## 8. Troubleshooting & Known Prototype Limitations
- **Check-in Blocked by Date:** Ensure `ALLOW_DEMO_ATTENDANCE_WINDOW=true` is set in `.env` before starting `uvicorn` for off-date demos.
- **No Gemini Key:** Mission Builder, Match Explanations, and Impact Narratives automatically use deterministic fallbacks labelled `fallback`.
- **SMS Demo Mode:** Live SMS is disabled by default; `SMSDeliveryLog` records `simulated` deliveries locally.
- **Academic Scope:** Uses SQLite single-node storage and local file uploads (`backend/uploads/`); not hardened for multi-region cloud deployment.
