import os
import uuid
import datetime
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from database import get_db
from auth import get_current_user
from models import User, OrganisationProfile, VerificationDocument
import schemas

router = APIRouter(prefix="/api/organisation/verification", tags=["Organisation Verification"])

if os.getenv("VERCEL"):
    UPLOAD_ROOT = Path("/tmp/sevapath_uploads/verification")
else:
    UPLOAD_ROOT = Path(__file__).resolve().parent.parent / "uploads" / "verification"

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".txt", ".doc", ".docx"}
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


def _get_org_profile(current_user: User) -> OrganisationProfile:
    if current_user.role != "organisation":
        raise HTTPException(status_code=403, detail="Organisation access only.")
    if not current_user.organisation_profile:
        raise HTTPException(status_code=404, detail="Organisation profile not found.")
    return current_user.organisation_profile


@router.get("")
def get_verification_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_profile(current_user)
    docs = [
        {
            "id": d.id,
            "doc_type": d.doc_type,
            "file_name": d.file_name,
            "content_type": d.content_type,
            "file_size": d.file_size,
            "uploaded_at": d.uploaded_at,
        }
        for d in (org.verification_documents or [])
    ]
    return {
        "org_id": org.id,
        "org_name": org.org_name,
        "registration_number": org.registration_number,
        "darpan_id": org.darpan_id,
        "org_type": org.org_type,
        "official_email": org.official_email or current_user.email,
        "contact": org.contact,
        "registered_address": org.registered_address,
        "description": org.description,
        "verification_status": org.verification_status,
        "verification_submitted_at": org.verification_submitted_at,
        "verification_reviewed_at": org.verification_reviewed_at,
        "rejection_reason": org.rejection_reason,
        "documents": docs,
    }


@router.post("/documents")
async def upload_verification_document(
    doc_type: str = Form("registration_certificate"),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_profile(current_user)
    if doc_type not in ("registration_certificate", "supporting_document"):
        raise HTTPException(status_code=400, detail="doc_type must be 'registration_certificate' or 'supporting_document'.")

    orig_name = Path(file.filename or "document.pdf").name
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File size exceeds 5 MB limit.")

    org_dir = UPLOAD_ROOT / str(org.id)
    org_dir.mkdir(parents=True, exist_ok=True)
    safe_filename = f"{uuid.uuid4().hex}_{orig_name}"
    dest_path = org_dir / safe_filename
    dest_path.write_bytes(content)

    doc = VerificationDocument(
        org_id=org.id,
        doc_type=doc_type,
        file_name=orig_name,
        content_type=file.content_type or "application/octet-stream",
        file_size=len(content),
        stored_path=str(dest_path),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    return {
        "message": "Document uploaded successfully.",
        "document": {
            "id": doc.id,
            "doc_type": doc.doc_type,
            "file_name": doc.file_name,
            "content_type": doc.content_type,
            "file_size": doc.file_size,
            "uploaded_at": doc.uploaded_at,
        },
    }


@router.delete("/documents/{doc_id}")
def delete_verification_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_profile(current_user)
    doc = db.query(VerificationDocument).filter(
        VerificationDocument.id == doc_id,
        VerificationDocument.org_id == org.id,
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    try:
        p = Path(doc.stored_path)
        if p.exists():
            p.unlink()
    except Exception:
        pass

    db.delete(doc)
    db.commit()
    return {"message": "Document removed."}


@router.get("/documents/{doc_id}")
def download_own_verification_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_profile(current_user)
    doc = db.query(VerificationDocument).filter(
        VerificationDocument.id == doc_id,
        VerificationDocument.org_id == org.id,
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    file_path = Path(doc.stored_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found on disk.")
    return FileResponse(
        path=str(file_path),
        filename=doc.file_name,
        media_type=doc.content_type or "application/octet-stream",
    )


@router.post("")
def submit_verification_request(
    data: schemas.OrganisationVerificationSubmitSchema,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = _get_org_profile(current_user)

    if org.verification_status == "verified":
        raise HTTPException(status_code=400, detail="Organisation is already verified.")

    # Require at least a registration certificate upload
    has_reg_cert = db.query(VerificationDocument).filter(
        VerificationDocument.org_id == org.id,
        VerificationDocument.doc_type == "registration_certificate",
    ).first() is not None
    if not has_reg_cert:
        raise HTTPException(
            status_code=400,
            detail="Please upload a registration certificate before submitting verification.",
        )

    org.org_name = data.org_name.strip()
    org.registration_number = data.registration_number.strip()
    org.darpan_id = data.darpan_id.strip() if data.darpan_id else None
    org.org_type = data.org_type.strip()
    org.official_email = data.official_email.strip().lower()
    org.contact = data.contact.strip()
    org.registered_address = data.registered_address.strip()
    org.description = data.description.strip()

    # Manual verification required: DARPAN ID does NOT auto-verify
    org.verification_status = "pending"
    org.verification_submitted_at = datetime.datetime.utcnow()
    org.rejection_reason = None

    db.commit()
    db.refresh(org)

    return {
        "message": "Verification request submitted for admin review.",
        "verification_status": org.verification_status,
        "verification_submitted_at": org.verification_submitted_at,
    }
