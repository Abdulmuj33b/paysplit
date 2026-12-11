import uuid
from urllib.parse import urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import get_authenticated_user
from app.database.connection import get_db
from app.core.config import settings
from app.integrations.dojah import dojah
from app.models.kyc import KYCProfile
from app.models.user import User
from app.schemas.kyc import KYCSubmission

router = APIRouter(prefix="/api/v1/kyc", tags=["KYC"])


@router.post("/verify")
async def submit_kyc(
    payload: KYCSubmission,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    # Request identity verification from Dojah.
    if payload.document_type == "NIN":
        result = await dojah.verify_nin(payload.document_number)
    else:
        result = await dojah.verify_bvn(payload.document_number)

    # A successful HTTP response alone is not sufficient.
    if not isinstance(result, dict) or not result.get("entity"):
        raise HTTPException(
            status_code=422,
            detail="Identity could not be verified by the provider."
        )

    profile = db.query(KYCProfile).filter(
        KYCProfile.user_id == user.id
    ).first()

    if not profile:
        profile = KYCProfile(
            user_id=user.id,
            country_code="NG",
        )
        db.add(profile)

    profile.provider = "dojah"
    profile.provider_reference = str(uuid.uuid4())
    profile.verification_status = "pending_liveness"

    db.commit()
    db.refresh(profile)

    return {
        "message": "Identity lookup successful. Liveness verification is still required.",
        "verification_status": profile.verification_status,
        "reference": profile.provider_reference,
    }


@router.get("/status")
def get_kyc_status(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    profile = db.query(KYCProfile).filter(
        KYCProfile.user_id == user.id
    ).first()

    if not profile:
        return {
            "verification_status": "unverified",
            "country_code": "NG",
        }

    return {
        "verification_status": profile.verification_status,
        "country_code": profile.country_code,
        "provider": profile.provider,
        "provider_reference": profile.provider_reference,
    }


import hashlib
import hmac
import json

from fastapi import Request


def _passed(value):
    return value is True or (
        isinstance(value, str)
        and value.lower() in {"success", "successful", "passed", "pass", "true"}
    )


def _verification_passed(payload):
    if payload.get("verification_status") != "Completed":
        return False

    if payload.get("status") is not True:
        return False

    steps = payload.get("data")
    if not isinstance(steps, dict):
        return False

    # Both government ID and selfie/liveness must be explicitly successful.
    for required_step in ("id", "selfie"):
        step = steps.get(required_step)
        if not isinstance(step, dict) or step.get("status") is not True:
            return False

    # Every other reported step with a status must also pass.
    for step in steps.values():
        if isinstance(step, dict) and "status" in step:
            if step["status"] is not True:
                return False

    # If AML screening is present, it must pass.
    aml = payload.get("aml")
    if isinstance(aml, dict) and aml.get("status") is not True:
        return False

    return True


@router.post("/webhook/dojah")
async def dojah_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    secret = settings.DOJAH_WEBHOOK_SECRET

    if not secret:
        raise HTTPException(
            status_code=503,
            detail="Dojah webhook is not configured."
        )

    raw_body = await request.body()
    signature = request.headers.get("x-dojah-signature", "")

    try:
        supplied_signature = bytes.fromhex(signature)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")

    expected_signature = hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).digest()

    if not hmac.compare_digest(expected_signature, supplied_signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature.")

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.")

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid webhook payload.")

    reference_id = payload.get("reference_id")

    if not isinstance(reference_id, str) or not reference_id:
        raise HTTPException(status_code=400, detail="Missing reference ID.")

    profile = db.query(KYCProfile).filter(
        KYCProfile.provider == "dojah",
        KYCProfile.provider_reference == reference_id,
    ).first()

    if not profile:
        raise HTTPException(status_code=404, detail="KYC reference not found.")

    if profile.verification_status in {"verified", "failed", "abandoned"}:
        return {
            "received": True,
            "processed": False,
            "reason": "Verification already finalized.",
        }

    status = payload.get("verification_status")

    if status == "Completed":
        profile.verification_status = (
            "verified" if _verification_passed(payload) else "failed"
        )
    elif status == "Failed":
        profile.verification_status = "failed"
    elif status == "Abandoned":
        profile.verification_status = "abandoned"
    elif status == "Pending":
        profile.verification_status = "pending_review"
    elif status == "Ongoing":
        profile.verification_status = "pending_liveness"
    else:
        return {"received": True, "processed": False}

    db.commit()

    return {"received": True, "processed": True}


@router.post("/start")
def start_dojah_verification(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    flow_url = settings.DOJAH_FLOW_URL

    if not flow_url:
        raise HTTPException(
            status_code=503,
            detail="Dojah verification flow URL is not configured."
        )

    profile = db.query(KYCProfile).filter(
        KYCProfile.user_id == user.id
    ).first()

    if not profile:
        profile = KYCProfile(user_id=user.id, country_code="NG")
        db.add(profile)

    if profile.verification_status == "verified":
        raise HTTPException(
            status_code=409,
            detail="User is already KYC verified."
        )

    reference = str(uuid.uuid4())
    profile.provider = "dojah"
    profile.provider_reference = reference
    profile.verification_status = "pending_liveness"
    db.commit()

    parts = urlsplit(flow_url)
    query = dict(
        item.split("=", 1) if "=" in item else (item, "")
        for item in parts.query.split("&") if item
    )
    query["reference_id"] = reference

    verification_url = urlunsplit((
        parts.scheme,
        parts.netloc,
        parts.path,
        urlencode(query),
        parts.fragment,
    ))

    return {
        "verification_url": verification_url,
        "reference_id": reference,
        "verification_status": profile.verification_status,
    }
