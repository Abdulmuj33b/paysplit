from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_authenticated_user
from app.database.connection import get_db
from app.models.beneficiary import Beneficiary
from app.models.user import User
from app.schemas.beneficiary import BeneficiaryCreate, BeneficiaryUpdate

router = APIRouter(
    prefix="/api/v1/beneficiaries",
    tags=["Beneficiaries"]
)


def serialize_beneficiary(item: Beneficiary):
    return {
        "id": str(item.id),
        "name": item.name,
        "bank_code": item.bank_code,
        "account_name": item.account_name,
        "account_number_last4": item.account_number[-4:],
        "is_active": item.is_active,
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_beneficiary(
    payload: BeneficiaryCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    item = Beneficiary(
        user_id=user.id,
        name=payload.name,
        bank_code=payload.bank_code,
        account_number=payload.account_number,
        account_name=payload.account_name,
    )

    db.add(item)
    db.commit()
    db.refresh(item)

    return serialize_beneficiary(item)


@router.get("/")
def list_beneficiaries(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    items = db.query(Beneficiary).filter(
        Beneficiary.user_id == user.id
    ).order_by(Beneficiary.name).all()

    return [serialize_beneficiary(item) for item in items]


@router.get("/{beneficiary_id}")
def get_beneficiary(
    beneficiary_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    item = db.query(Beneficiary).filter(
        Beneficiary.id == beneficiary_id,
        Beneficiary.user_id == user.id,
    ).first()

    if not item:
        raise HTTPException(status_code=404, detail="Beneficiary not found.")

    return serialize_beneficiary(item)


@router.patch("/{beneficiary_id}")
def update_beneficiary(
    beneficiary_id: UUID,
    payload: BeneficiaryUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    item = db.query(Beneficiary).filter(
        Beneficiary.id == beneficiary_id,
        Beneficiary.user_id == user.id,
    ).first()

    if not item:
        raise HTTPException(status_code=404, detail="Beneficiary not found.")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)

    db.commit()
    db.refresh(item)

    return serialize_beneficiary(item)


@router.delete("/{beneficiary_id}")
def delete_beneficiary(
    beneficiary_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    item = db.query(Beneficiary).filter(
        Beneficiary.id == beneficiary_id,
        Beneficiary.user_id == user.id,
    ).first()

    if not item:
        raise HTTPException(status_code=404, detail="Beneficiary not found.")

    item.is_active = False
    db.commit()

    return {"message": "Beneficiary deactivated successfully."}
