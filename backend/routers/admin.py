import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from database import get_db
from auth import require_admin
from models import User, VolunteerProfile, OrganisationProfile, VerificationDocument, Mission
import schemas
from notification_service import create_notification

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.get("/overview")
def get_admin_overview(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    total_volunteers = db.query(VolunteerProfile).count()
    total_organisations = db.query(OrganisationProfile).count()
    pending_verifications = db.query(OrganisationProfile).filter(
        OrganisationProfile.verification_status == "pending"
    ).count()
    verified_organisations = db.query(OrganisationProfile).filter(
        OrganisationProfile.verification_status == "verified"
    ).count()
    rejected_organisations = db.query(OrganisationProfile).filter(
        OrganisationProfile.verification_status == "rejected"
    ).count()

    total_missions = db.query(Mission).count()
    active_missions = db.query(Mission).filter(
        Mission.status.in_(["published", "recruiting", "preparing", "ready", "in_progress"])
    ).count()
    completed_missions = db.query(Mission).filter(Mission.status == "completed").count()

    return {
        "total_volunteers": total_volunteers,
        "total_organisations": total_organisations,
        "pending_verifications": pending_verifications,
        "verified_organisations": verified_organisations,
        "rejected_organisations": rejected_organisations,
        "total_missions": total_missions,
        "active_missions": active_missions,
        "completed_missions": completed_missions,
    }


@router.get("/volunteers")
def list_volunteers(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    volunteers = db.query(VolunteerProfile).order_by(VolunteerProfile.id.desc()).all()
    results = []
    for v in volunteers:
        results.append({
            "id": v.id,
            "user_id": v.user_id,
            "email": v.user.email if v.user else "",
            "is_active": bool(v.user.is_active) if v.user else True,
            "name": v.name,
            "age": v.age,
            "contact": v.contact,
            "skills": v.skills or [],
            "interests": v.interests or [],
            "experience_level": v.experience_level,
            "neighbourhood_name": v.neighbourhood_name,
            "max_distance_km": v.max_distance_km,
            "applications_count": len(v.applications or []),
            "created_at": v.user.created_at if v.user else None,
        })
    return results


@router.get("/organisations")
def list_organisations(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    orgs = db.query(OrganisationProfile).order_by(OrganisationProfile.id.desc()).all()
    results = []
    for o in orgs:
        docs = [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "file_name": d.file_name,
                "content_type": d.content_type,
                "file_size": d.file_size,
                "uploaded_at": d.uploaded_at,
            }
            for d in (o.verification_documents or [])
        ]
        results.append({
            "id": o.id,
            "user_id": o.user_id,
            "email": o.user.email if o.user else "",
            "is_active": bool(o.user.is_active) if o.user else True,
            "org_name": o.org_name,
            "contact": o.contact,
            "location_city": o.location_city,
            "description": o.description,
            "registration_number": o.registration_number,
            "darpan_id": o.darpan_id,
            "org_type": o.org_type,
            "official_email": o.official_email,
            "registered_address": o.registered_address,
            "verification_status": o.verification_status,
            "verification_submitted_at": o.verification_submitted_at,
            "verification_reviewed_at": o.verification_reviewed_at,
            "rejection_reason": o.rejection_reason,
            "documents": docs,
            "missions_count": len(o.missions or []),
        })
    return results


@router.get("/missions")
def list_all_missions_admin(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    missions = db.query(Mission).order_by(Mission.id.desc()).all()
    results = []
    for m in missions:
        total_needed = sum((r.people_needed or 0) for r in (m.roles or []))
        results.append({
            "id": m.id,
            "title": m.title,
            "cause": m.cause,
            "date": m.date,
            "time_slot": m.time_slot,
            "city": m.city,
            "neighbourhood_name": m.neighbourhood_name,
            "status": m.status,
            "org_id": m.org_id,
            "org_name": m.organisation.org_name if m.organisation else "Unknown",
            "org_verification_status": m.organisation.verification_status if m.organisation else "not_submitted",
            "roles_count": len(m.roles or []),
            "total_people_needed": total_needed,
            "ai_generated": m.ai_generated,
            "created_at": m.created_at,
        })
    return results


@router.patch("/users/{user_id}/status")
def update_user_account_status(
    user_id: int,
    data: schemas.AdminAccountStatusSchema,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found.")
    if target_user.id == admin_user.id:
        raise HTTPException(status_code=400, detail="Administrators cannot suspend their own account.")
    if target_user.role == "admin":
        raise HTTPException(status_code=403, detail="Cannot modify another administrator account status.")

    target_user.is_active = bool(data.is_active)
    db.commit()
    db.refresh(target_user)
    state_str = "activated" if target_user.is_active else "suspended"
    return {
        "message": f"Account {target_user.email} has been {state_str}.",
        "user_id": target_user.id,
        "is_active": target_user.is_active,
    }


@router.patch("/verifications/{org_id}/decision")
def review_organisation_verification(
    org_id: int,
    data: schemas.AdminVerificationDecisionSchema,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    org = db.query(OrganisationProfile).filter(OrganisationProfile.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organisation not found.")

    decision = data.decision.strip().lower()
    if decision not in ("verified", "rejected"):
        raise HTTPException(status_code=400, detail="Decision must be 'verified' or 'rejected'.")

    if decision == "rejected" and not (data.rejection_reason and data.rejection_reason.strip()):
        raise HTTPException(status_code=400, detail="Please provide a rejection reason when rejecting verification.")

    org.verification_status = decision
    org.verification_reviewed_at = datetime.datetime.utcnow()
    org.verification_reviewed_by = admin_user.id
    org.rejection_reason = data.rejection_reason.strip() if decision == "rejected" else None

    if org.user_id:
        if decision == "verified":
            create_notification(
                db=db,
                recipient_user_id=org.user_id,
                notification_type="verification_approved",
                title="NGO Verification Approved",
                message=f"Congratulations! '{org.org_name}' is now verified and authorized to publish missions.",
                action_url="/org/verification",
                event_key=f"org_ver_ok_{org.id}_{datetime.datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                send_sms=True,
            )
        else:
            create_notification(
                db=db,
                recipient_user_id=org.user_id,
                notification_type="verification_rejected",
                title="NGO Verification Needs Correction",
                message=f"Verification for '{org.org_name}' was rejected: {org.rejection_reason}",
                action_url="/org/verification",
                event_key=f"org_ver_rej_{org.id}_{datetime.datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            )

    db.commit()
    db.refresh(org)

    return {
        "message": f"Organisation '{org.org_name}' marked as {decision}.",
        "org_id": org.id,
        "verification_status": org.verification_status,
        "rejection_reason": org.rejection_reason,
    }


@router.get("/verification-documents/{doc_id}")
def download_verification_document(
    doc_id: int,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    doc = db.query(VerificationDocument).filter(VerificationDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    file_path = Path(doc.stored_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Uploaded document file is missing on disk.")
    return FileResponse(
        path=str(file_path),
        filename=doc.file_name,
        media_type=doc.content_type or "application/octet-stream",
    )
