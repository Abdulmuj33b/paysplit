from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_authenticated_user
from app.database.connection import get_db
from app.models.beneficiary import Beneficiary
from app.models.split_rule import SplitRule
from app.models.user import User
from app.schemas.split_rule import SplitRuleCreate, SplitRuleUpdate

router = APIRouter(
    prefix="/api/v1/split-rules",
    tags=["Split Rules"]
)


def validate_beneficiary(
    db: Session,
    beneficiary_id: UUID | None,
    user_id: UUID,
):
    if beneficiary_id is None:
        return

    beneficiary = db.query(Beneficiary).filter(
        Beneficiary.id == beneficiary_id,
        Beneficiary.user_id == user_id,
        Beneficiary.is_active.is_(True),
    ).first()

    if not beneficiary:
        raise HTTPException(
            status_code=400,
            detail="Beneficiary is invalid or inactive."
        )


def validate_percentage_capacity(
    db: Session,
    user_id: UUID,
    percentage: int | None,
    exclude_id: UUID | None = None,
):
    if percentage is None:
        return

    query = db.query(SplitRule).filter(
        SplitRule.user_id == user_id,
        SplitRule.rule_type == "percentage",
    )

    if exclude_id:
        query = query.filter(SplitRule.id != exclude_id)

    existing_total = sum(
        rule.percentage or 0 for rule in query.all()
    )

    if existing_total + percentage > 100:
        raise HTTPException(
            status_code=400,
            detail="Total percentage allocation cannot exceed 100%."
        )


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_split_rule(
    payload: SplitRuleCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    validate_beneficiary(db, payload.beneficiary_id, user.id)

    if payload.rule_type == "percentage":
        validate_percentage_capacity(
            db, user.id, payload.percentage
        )

    item = SplitRule(
        user_id=user.id,
        **payload.model_dump()
    )

    db.add(item)
    db.commit()
    db.refresh(item)

    return item


@router.get("/")
def list_split_rules(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    return db.query(SplitRule).filter(
        SplitRule.user_id == user.id
    ).order_by(SplitRule.priority, SplitRule.rule_name).all()


@router.get("/{rule_id}")
def get_split_rule(
    rule_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    item = db.query(SplitRule).filter(
        SplitRule.id == rule_id,
        SplitRule.user_id == user.id,
    ).first()

    if not item:
        raise HTTPException(status_code=404, detail="Split rule not found.")

    return item


@router.put("/{rule_id}")
def update_split_rule(
    rule_id: UUID,
    payload: SplitRuleUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    item = db.query(SplitRule).filter(
        SplitRule.id == rule_id,
        SplitRule.user_id == user.id,
    ).first()

    if not item:
        raise HTTPException(status_code=404, detail="Split rule not found.")

    validate_beneficiary(db, payload.beneficiary_id, user.id)

    if payload.rule_type == "percentage":
        validate_percentage_capacity(
            db, user.id, payload.percentage, exclude_id=item.id
        )

    for field, value in payload.model_dump().items():
        setattr(item, field, value)

    db.commit()
    db.refresh(item)

    return item


@router.delete("/{rule_id}")
def delete_split_rule(
    rule_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    item = db.query(SplitRule).filter(
        SplitRule.id == rule_id,
        SplitRule.user_id == user.id,
    ).first()

    if not item:
        raise HTTPException(status_code=404, detail="Split rule not found.")

    db.delete(item)
    db.commit()

    return {"message": "Split rule deleted successfully."}
