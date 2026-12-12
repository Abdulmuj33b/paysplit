from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_authenticated_user
from app.database.connection import get_db
from app.models.payout import BeneficiaryPayout
from app.models.salary_cycle import SalaryCycle
from app.models.user import User
from app.services.payout_execution import submit_payout, reconcile_payout

router = APIRouter(
    prefix="/api/v1/payouts",
    tags=["Payouts"],
)


def serialize_payout(item):
    return {
        "id": str(item.id),
        "salary_cycle_id": str(item.salary_cycle_id),
        "beneficiary_id": str(item.beneficiary_id),
        "amount_kobo": item.amount_kobo,
        "bank_code": item.bank_code,
        "account_name": item.account_name,
        "account_number_last4": item.account_number[-4:],
        "provider": item.provider,
        "reference": item.reference,
        "provider_transaction_id": item.provider_transaction_id,
        "status": item.status,
    }


def get_owned_payout(db: Session, payout_id: UUID, user_id: UUID):
    return db.scalar(
        select(BeneficiaryPayout)
        .join(
            SalaryCycle,
            SalaryCycle.id == BeneficiaryPayout.salary_cycle_id,
        )
        .where(
            BeneficiaryPayout.id == payout_id,
            SalaryCycle.user_id == user_id,
        )
    )


@router.get("/")
def list_payouts(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    items = db.scalars(
        select(BeneficiaryPayout)
        .join(
            SalaryCycle,
            SalaryCycle.id == BeneficiaryPayout.salary_cycle_id,
        )
        .where(SalaryCycle.user_id == user.id)
        .order_by(BeneficiaryPayout.reference)
    ).all()

    return [serialize_payout(item) for item in items]


@router.get("/{payout_id}")
def get_payout(
    payout_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    item = get_owned_payout(db, payout_id, user.id)

    if not item:
        raise HTTPException(404, "Payout not found.")

    return serialize_payout(item)


@router.post("/{payout_id}/submit")
async def submit_payout_route(
    payout_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    if not user.is_active:
        raise HTTPException(403, "Account is inactive.")

    item = get_owned_payout(db, payout_id, user.id)

    if not item:
        raise HTTPException(404, "Payout not found.")

    if item.status != "pending":
        raise HTTPException(409, "Only pending payouts can be submitted.")

    try:
        return await submit_payout(db, payout_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{payout_id}/reconcile")
async def reconcile_payout_route(
    payout_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    item = get_owned_payout(db, payout_id, user.id)

    if not item:
        raise HTTPException(404, "Payout not found.")

    try:
        return await reconcile_payout(db, payout_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
