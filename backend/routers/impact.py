from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from auth import get_current_user, require_admin
from models import (
    User,
    Mission,
    MissionRole,
    Application,
    Attendance,
    TrainingAssignment,
    TrainingProgress,
    BackupActivationLog,
    VolunteerFeedback,
    VolunteerExperience,
    OrganisationProfile,
    VolunteerProfile,
    MissionImpactReport,
)
import schemas
from gemini_service import generate_impact_narrative
from growth_service import evaluate_volunteer_achievements

router = APIRouter(tags=["Community Impact"])


def _compute_mission_verified_stats(db: Session, mission: Mission):
    confirmed_apps = (
        db.query(Application)
        .join(MissionRole)
        .filter(MissionRole.mission_id == mission.id, Application.status == "confirmed")
        .all()
    )
    verified_vols = 0
    verified_minutes = 0
    for app in confirmed_apps:
        att = db.query(Attendance).filter(Attendance.assignment_id == app.id, Attendance.status == "verified").first()
        if att:
            verified_vols += 1
            verified_minutes += max(0, int(att.total_duration_minutes or 0))
    return verified_vols, round(verified_minutes / 60.0, 2)


def _serialize_impact_report(r: MissionImpactReport) -> Dict[str, Any]:
    return {
        "id": r.id,
        "mission_id": r.mission_id,
        "mission_title": r.mission.title if r.mission else "",
        "mission_date": r.mission.date if r.mission else "",
        "cause": r.mission.cause if r.mission else "",
        "org_id": r.org_id,
        "org_name": r.organisation.org_name if r.organisation else "",
        "objective": r.objective,
        "outcome_summary": r.outcome_summary,
        "beneficiaries_reached": r.beneficiaries_reached,
        "service_units_delivered": r.service_units_delivered,
        "unit_type": r.unit_type,
        "verified_volunteers_count": r.verified_volunteers_count,
        "verified_hours_total": r.verified_hours_total,
        "challenges_encountered": r.challenges_encountered,
        "lessons_learned": r.lessons_learned,
        "future_recommendations": r.future_recommendations,
        "ai_narrative_summary": r.ai_narrative_summary,
        "ai_narrative_source": r.ai_narrative_source,
        "created_at": r.created_at,
        "updated_at": r.updated_at,
    }


# -------------------------------------------------------------
# MISSION IMPACT REPORTING (TASK 14.1 & 14.6)
# -------------------------------------------------------------

@router.post("/api/organisation/missions/{mission_id}/impact-report")
def create_mission_impact_report(
    mission_id: int,
    data: schemas.MissionImpactReportCreateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    org = current_user.organisation_profile

    mission = db.query(Mission).filter(Mission.id == mission_id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    if mission.org_id != org.id:
        raise HTTPException(status_code=403, detail="Unauthorized to report impact for this mission.")
    if mission.status != "completed":
        raise HTTPException(status_code=400, detail="Impact report can only be submitted after mission completion.")

    existing = db.query(MissionImpactReport).filter(MissionImpactReport.mission_id == mission.id).first()
    if existing:
        raise HTTPException(status_code=409, detail="Impact report already exists for this mission. Use PUT to edit.")

    if data.beneficiaries_reached < 0 or data.service_units_delivered < 0:
        raise HTTPException(status_code=400, detail="Beneficiaries reached and service units cannot be negative.")

    verified_vols, verified_hours = _compute_mission_verified_stats(db, mission)

    narrative = data.ai_narrative_summary
    narrative_src = "manual" if narrative else None
    if data.generate_ai_summary and not narrative:
        ai_res = generate_impact_narrative(
            mission.title,
            mission.cause,
            verified_vols,
            verified_hours,
            data.beneficiaries_reached,
            data.service_units_delivered,
            data.unit_type,
            data.outcome_summary,
        )
        narrative = ai_res["summary"]
        narrative_src = ai_res["source"]

    report = MissionImpactReport(
        mission_id=mission.id,
        org_id=org.id,
        objective=data.objective.strip(),
        outcome_summary=data.outcome_summary.strip(),
        beneficiaries_reached=data.beneficiaries_reached,
        service_units_delivered=data.service_units_delivered,
        unit_type=data.unit_type.strip(),
        verified_volunteers_count=verified_vols,
        verified_hours_total=verified_hours,
        challenges_encountered=data.challenges_encountered,
        lessons_learned=data.lessons_learned,
        future_recommendations=data.future_recommendations,
        ai_narrative_summary=narrative,
        ai_narrative_source=narrative_src,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return _serialize_impact_report(report)


@router.put("/api/organisation/missions/{mission_id}/impact-report")
def update_mission_impact_report(
    mission_id: int,
    data: schemas.MissionImpactReportCreateSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    org = current_user.organisation_profile

    mission = db.query(Mission).filter(Mission.id == mission_id, Mission.org_id == org.id).first()
    if not mission:
        raise HTTPException(status_code=404, detail="Mission not found.")
    report = db.query(MissionImpactReport).filter(MissionImpactReport.mission_id == mission.id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Impact report not found. Submit one first.")
    if data.beneficiaries_reached < 0 or data.service_units_delivered < 0:
        raise HTTPException(status_code=400, detail="Beneficiaries reached and service units cannot be negative.")

    verified_vols, verified_hours = _compute_mission_verified_stats(db, mission)
    report.objective = data.objective.strip()
    report.outcome_summary = data.outcome_summary.strip()
    report.beneficiaries_reached = data.beneficiaries_reached
    report.service_units_delivered = data.service_units_delivered
    report.unit_type = data.unit_type.strip()
    report.verified_volunteers_count = verified_vols
    report.verified_hours_total = verified_hours
    report.challenges_encountered = data.challenges_encountered
    report.lessons_learned = data.lessons_learned
    report.future_recommendations = data.future_recommendations

    if data.generate_ai_summary:
        ai_res = generate_impact_narrative(
            mission.title,
            mission.cause,
            verified_vols,
            verified_hours,
            data.beneficiaries_reached,
            data.service_units_delivered,
            data.unit_type,
            data.outcome_summary,
        )
        report.ai_narrative_summary = ai_res["summary"]
        report.ai_narrative_source = ai_res["source"]
    elif data.ai_narrative_summary is not None:
        report.ai_narrative_summary = data.ai_narrative_summary
        report.ai_narrative_source = "manual"

    db.commit()
    db.refresh(report)
    return _serialize_impact_report(report)


# -------------------------------------------------------------
# VOLUNTEER MY IMPACT DASHBOARD (TASK 14.2)
# -------------------------------------------------------------

@router.get("/api/volunteer/impact")
def get_volunteer_impact_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "volunteer" or not current_user.volunteer_profile:
        raise HTTPException(status_code=403, detail="Volunteer access only.")
    vol = current_user.volunteer_profile

    exps = (
        db.query(VolunteerExperience)
        .filter(VolunteerExperience.volunteer_id == vol.id)
        .order_by(VolunteerExperience.verified_at.desc())
        .all()
    )
    total_hours = round(sum(e.verified_duration_minutes for e in exps) / 60.0, 2)
    total_tasks = sum(e.verified_tasks_count for e in exps)
    causes = sorted({e.mission.cause for e in exps if e.mission and e.mission.cause})
    achievements = evaluate_volunteer_achievements(db, vol.id)

    timeline = []
    for e in exps:
        report = db.query(MissionImpactReport).filter(MissionImpactReport.mission_id == e.mission_id).first()
        timeline.append({
            "mission_id": e.mission_id,
            "mission_title": e.mission.title if e.mission else "",
            "cause": e.mission.cause if e.mission else "",
            "org_name": e.organisation.org_name if e.organisation else "",
            "role_name": e.role_name,
            "completion_date": e.mission_completion_date,
            "personal_verified_hours": round(e.verified_duration_minutes / 60.0, 2),
            "personal_verified_tasks": e.verified_tasks_count,
            "mission_reported_outcome": {
                "beneficiaries_reached": report.beneficiaries_reached,
                "service_units_delivered": report.service_units_delivered,
                "unit_type": report.unit_type,
                "outcome_summary": report.outcome_summary,
                "note": "Organisation-reported mission-level outcome (not individual credit)",
            } if report else None,
        })

    db.commit()
    return {
        "personal_contribution": {
            "completed_missions": len(exps),
            "verified_hours": total_hours,
            "verified_tasks_completed": total_tasks,
            "causes_supported": causes,
        },
        "milestones": [{"title": a.title, "description": a.description, "awarded_at": a.awarded_at} for a in achievements],
        "contribution_timeline": timeline,
    }


# -------------------------------------------------------------
# ORGANISATION IMPACT DASHBOARD (TASK 14.3 & 14.5)
# -------------------------------------------------------------

@router.get("/api/organisation/impact")
def get_organisation_impact_dashboard(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "organisation" or not current_user.organisation_profile:
        raise HTTPException(status_code=403, detail="Organisation access only.")
    org = current_user.organisation_profile

    query = db.query(Mission).filter(Mission.org_id == org.id)
    if start_date:
        query = query.filter(Mission.date >= start_date)
    if end_date:
        query = query.filter(Mission.date <= end_date)
    missions = query.order_by(Mission.date.desc()).all()

    total_missions = len(missions)
    completed = [m for m in missions if m.status == "completed"]
    cancelled = [m for m in missions if m.status == "cancelled"]
    terminal_count = len(completed) + len(cancelled)
    completion_rate = round((len(completed) / terminal_count) * 100.0, 1) if terminal_count > 0 else None

    mission_ids = [m.id for m in missions]
    unique_vols = set()
    total_verified_minutes = 0
    expected_attendees = 0
    verified_attendees = 0
    absent_attendees = 0
    total_primary_slots = 0
    filled_primary_slots = 0

    for m in missions:
        for r in m.roles:
            total_primary_slots += max(1, int(r.people_needed or 1))
            confirmed_in_role = 0
            for a in r.applications:
                if a.status == "confirmed":
                    confirmed_in_role += 1
                    expected_attendees += 1
                    att = db.query(Attendance).filter(Attendance.assignment_id == a.id).first()
                    if att and att.status == "verified":
                        verified_attendees += 1
                        unique_vols.add(a.volunteer_id)
                        total_verified_minutes += max(0, int(att.total_duration_minutes or 0))
                    elif att and att.status == "absent":
                        absent_attendees += 1
            filled_primary_slots += min(max(1, int(r.people_needed or 1)), confirmed_in_role)

    attendance_rate = round((verified_attendees / expected_attendees) * 100.0, 1) if expected_attendees > 0 else None
    no_show_rate = round((absent_attendees / expected_attendees) * 100.0, 1) if expected_attendees > 0 else None
    primary_fulfilment_rate = round((filled_primary_slots / total_primary_slots) * 100.0, 1) if total_primary_slots > 0 else None

    # Training completion rate
    req_trainings = (
        db.query(TrainingAssignment)
        .filter(TrainingAssignment.mission_id.in_(mission_ids))
        .all()
        if mission_ids else []
    )
    req_only = [ta for ta in req_trainings if ta.module and ta.module.is_required]
    req_done = [ta for ta in req_only if ta.progress and ta.progress.status == "completed"]
    training_completion_rate = round((len(req_done) / len(req_only)) * 100.0, 1) if req_only else None

    # Backup stats
    bk_logs = (
        db.query(BackupActivationLog)
        .filter(BackupActivationLog.mission_id.in_(mission_ids))
        .all()
        if mission_ids else []
    )
    resolved_bk = [b for b in bk_logs if b.status in ("accepted", "declined")]
    accepted_bk = [b for b in bk_logs if b.status == "accepted"]
    backup_success_rate = round((len(accepted_bk) / len(resolved_bk)) * 100.0, 1) if resolved_bk else None

    # Avg volunteer experience rating
    vol_fbs = (
        db.query(VolunteerFeedback)
        .filter(VolunteerFeedback.mission_id.in_(mission_ids))
        .all()
        if mission_ids else []
    )
    avg_vol_rating = round(sum(f.overall_rating for f in vol_fbs) / len(vol_fbs), 2) if vol_fbs else None

    # Reported mission outcomes (do not combine incompatible service units)
    reports = (
        db.query(MissionImpactReport)
        .filter(MissionImpactReport.mission_id.in_(mission_ids))
        .all()
        if mission_ids else []
    )
    reported_beneficiary_contacts = sum(r.beneficiaries_reached for r in reports)
    units_by_type: Dict[str, float] = {}
    for r in reports:
        units_by_type[r.unit_type] = round(units_by_type.get(r.unit_type, 0.0) + (r.service_units_delivered or 0.0), 2)

    report_by_mission = {r.mission_id: _serialize_impact_report(r) for r in reports}
    mission_breakdown = [
        {
            "mission_id": m.id,
            "title": m.title,
            "cause": m.cause,
            "date": m.date,
            "status": m.status,
            "impact_report": report_by_mission.get(m.id),
        }
        for m in missions
    ]

    return {
        "kpis": {
            "total_missions_created": total_missions,
            "completed_missions": len(completed),
            "cancelled_missions": len(cancelled),
            "unique_participating_volunteers": len(unique_vols),
            "total_verified_volunteer_hours": round(total_verified_minutes / 60.0, 2),
            "mission_completion_rate": completion_rate,
            "attendance_rate": attendance_rate,
            "no_show_rate": no_show_rate,
            "primary_position_fulfilment_rate": primary_fulfilment_rate,
            "training_completion_rate": training_completion_rate,
            "backup_success_rate": backup_success_rate,
            "backup_activations_total": len(bk_logs),
            "avg_volunteer_experience_rating": avg_vol_rating,
            "reported_beneficiary_contacts": reported_beneficiary_contacts,
            "service_units_by_type": units_by_type,
        },
        "metric_definitions": {
            "mission_completion_rate": "completed_missions / (completed_missions + cancelled_missions)",
            "attendance_rate": "verified_attendees / confirmed_participants_expected",
            "training_completion_rate": "completed_required_training_assignments / required_training_assignments",
            "backup_success_rate": "accepted_replacements / resolved_replacement_offers",
        },
        "missions": mission_breakdown,
    }


# -------------------------------------------------------------
# ADMIN PLATFORM IMPACT DASHBOARD (TASK 14.4)
# -------------------------------------------------------------

@router.get("/api/admin/impact")
def get_admin_platform_impact(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    total_volunteers = db.query(VolunteerProfile).count()
    total_orgs = db.query(OrganisationProfile).count()
    verified_orgs = db.query(OrganisationProfile).filter(OrganisationProfile.verification_status == "verified").count()
    pending_orgs = db.query(OrganisationProfile).filter(OrganisationProfile.verification_status == "pending").count()
    rejected_orgs = db.query(OrganisationProfile).filter(OrganisationProfile.verification_status == "rejected").count()

    all_missions = db.query(Mission).all()
    completed_missions = [m for m in all_missions if m.status == "completed"]
    cancelled_missions = [m for m in all_missions if m.status == "cancelled"]

    cause_distribution: Dict[str, int] = {}
    for m in all_missions:
        cause_distribution[m.cause] = cause_distribution.get(m.cause, 0) + 1

    verified_att_rows = db.query(Attendance).filter(Attendance.status == "verified").all()
    absent_att_count = db.query(Attendance).filter(Attendance.status == "absent").count()
    verified_hours = round(sum(max(0, int(a.total_duration_minutes or 0)) for a in verified_att_rows) / 60.0, 2)
    active_volunteers = len({a.volunteer_id for a in verified_att_rows})

    bk_logs = db.query(BackupActivationLog).all()
    bk_outcomes = {
        "offered": sum(1 for b in bk_logs if b.status == "offered"),
        "accepted": sum(1 for b in bk_logs if b.status == "accepted"),
        "declined": sum(1 for b in bk_logs if b.status == "declined"),
        "unfilled": sum(1 for b in bk_logs if b.status == "unfilled"),
    }

    reports = db.query(MissionImpactReport).all()
    reported_beneficiary_contacts = sum(r.beneficiaries_reached for r in reports)
    units_by_type: Dict[str, float] = {}
    for r in reports:
        units_by_type[r.unit_type] = round(units_by_type.get(r.unit_type, 0.0) + (r.service_units_delivered or 0.0), 2)

    return {
        "platform_kpis": {
            "total_volunteers": total_volunteers,
            "active_verified_volunteers": active_volunteers,
            "total_organisations": total_orgs,
            "verified_organisations": verified_orgs,
            "total_missions": len(all_missions),
            "completed_missions": len(completed_missions),
            "cancelled_missions": len(cancelled_missions),
            "verified_participation_hours": verified_hours,
            "reported_beneficiary_contacts": reported_beneficiary_contacts,
            "impact_reports_submitted": len(reports),
        },
        "cause_distribution": cause_distribution,
        "attendance_trends": {
            "verified_attendances": len(verified_att_rows),
            "verified_absences": absent_att_count,
        },
        "backup_outcomes": bk_outcomes,
        "verification_stats": {
            "verified": verified_orgs,
            "pending": pending_orgs,
            "rejected": rejected_orgs,
            "not_submitted": max(0, total_orgs - verified_orgs - pending_orgs - rejected_orgs),
        },
        "service_units_by_type": units_by_type,
        "recent_reports": [_serialize_impact_report(r) for r in reports[:10]],
    }
