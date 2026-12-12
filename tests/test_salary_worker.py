from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.salary_cycle import SalaryCycle
from app.scheduler.worker import run_salary_cycle_batch
from test_salary_execution import prepare_salary


def test_worker_processes_salary_once(db):
    user, payment, _ = prepare_salary(db)
    _, funding_payment, _ = prepare_salary(db)
    funding_payment.purpose = "wallet_funding"
    db.flush()

    def session_factory():
        return Session(
            bind=db.connection(),
            join_transaction_mode="create_savepoint",
        )

    first_run = run_salary_cycle_batch(
        batch_size=50,
        session_factory=session_factory,
    )

    assert first_run["found"] == 1
    assert first_run["processed"] == 1
    assert first_run["failed"] == 0

    funding_cycle = db.scalar(
        select(SalaryCycle).where(
            SalaryCycle.payment_id == funding_payment.id
        )
    )
    assert funding_cycle is None

    cycle = db.scalar(
        select(SalaryCycle).where(
            SalaryCycle.payment_id == payment.id
        )
    )
    assert cycle is not None
    assert cycle.user_id == user.id
    assert cycle.status == "completed"

    second_run = run_salary_cycle_batch(
        batch_size=50,
        session_factory=session_factory,
    )

    assert second_run["found"] == 0
    assert second_run["processed"] == 0

    cycles = db.scalars(
        select(SalaryCycle).where(
            SalaryCycle.payment_id == payment.id
        )
    ).all()
    assert len(cycles) == 1


def test_worker_rejects_invalid_batch_size():
    import pytest

    with pytest.raises(ValueError, match="Batch size"):
        run_salary_cycle_batch(batch_size=0)
