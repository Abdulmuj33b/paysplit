from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_authenticated_user
from app.database.connection import get_db
from app.models.salary_cycle import SalaryCycle
from app.models.user import User
from app.services.salary_execution import execute_salary_split

router = APIRouter(
    prefix="/api/v1/salary-cycles",
    tags=["Salary Cycles"],
)


def serialize_cycle(item):
    return {
        "id": str(item.id),
        "payment_id": str(item.payment_id),
        "cycle_reference": item.cycle_reference,
        "salary_kobo": item.salary_kobo,
        "total_allocated_kobo": item.total_allocated_kobo,
        "remaining_kobo": item.remaining_kobo,
        "status": item.status,
        "created_at": item.created_at,
        "executed_at": item.executed_at,
    }


@router.post("/execute/{payment_id}")
def execute_cycle(
    payment_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    if not user.is_active:
        raise HTTPException(403, "Account is inactive.")

    try:
        return execute_salary_split(db, user.id, payment_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/")
def list_cycles(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    items = db.scalars(
        select(SalaryCycle)
        .where(SalaryCycle.user_id == user.id)
        .order_by(SalaryCycle.created_at.desc())
    ).all()

    return [serialize_cycle(item) for item in items]


@router.get("/{cycle_id}")
def get_cycle(
    cycle_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    item = db.scalar(
        select(SalaryCycle).where(
            SalaryCycle.id == cycle_id,
            SalaryCycle.user_id == user.id,
        )
    )

    if not item:
        raise HTTPException(404, "Salary cycle not found.")

    return serialize_cycle(item)
