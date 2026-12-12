import logging

from sqlalchemy import select

from app.database.connection import SessionLocal
from app.models.payment import PaymentTransaction
from app.models.salary_cycle import SalaryCycle
from app.models.payout import BeneficiaryPayout
from app.services.payout_execution import reconcile_payout
from app.services.salary_execution import execute_salary_split

logger = logging.getLogger("paysplit.worker")


def run_salary_cycle_batch(
    batch_size: int = 50,
    session_factory=SessionLocal,
) -> dict:
    """Process confirmed salary payments that have not been allocated."""

    if not 1 <= batch_size <= 200:
        raise ValueError("Batch size must be between 1 and 200.")

    with session_factory() as db:
        payment_ids = db.scalars(
            select(PaymentTransaction.id)
            .outerjoin(
                SalaryCycle,
                SalaryCycle.payment_id == PaymentTransaction.id,
            )
            .where(
                PaymentTransaction.status == "successful",
                PaymentTransaction.purpose == "salary",
                PaymentTransaction.currency == "NGN",
                SalaryCycle.id.is_(None),
            )
            .order_by(PaymentTransaction.id)
            .limit(batch_size)
        ).all()

    results = {
        "found": len(payment_ids),
        "processed": 0,
        "failed": 0,
        "items": [],
    }

    for payment_id in payment_ids:
        with session_factory() as db:
            try:
                payment = db.get(PaymentTransaction, payment_id)

                if not payment or payment.status != "successful":
                    continue

                result = execute_salary_split(
                    db,
                    payment.user_id,
                    payment.id,
                )

                results["processed"] += 1
                results["items"].append(result)

            except Exception:
                results["failed"] += 1
                logger.exception(
                    "Salary allocation failed for payment %s",
                    payment_id,
                )

    return results


async def run_payout_reconciliation_batch(
    batch_size: int = 50,
    session_factory=SessionLocal,
) -> dict:
    """Reconcile submitted payouts without resubmitting transfers."""

    if not 1 <= batch_size <= 200:
        raise ValueError("Batch size must be between 1 and 200.")

    with session_factory() as db:
        payout_ids = db.scalars(
            select(BeneficiaryPayout.id)
            .where(BeneficiaryPayout.status == "processing")
            .order_by(BeneficiaryPayout.id)
            .limit(batch_size)
        ).all()

    results = {
        "found": len(payout_ids),
        "processed": 0,
        "failed": 0,
        "items": [],
    }

    for payout_id in payout_ids:
        with session_factory() as db:
            try:
                result = await reconcile_payout(db, payout_id)
                results["processed"] += 1
                results["items"].append(result)

            except Exception:
                results["failed"] += 1
                logger.exception(
                    "Payout reconciliation failed for payout %s",
                    payout_id,
                )

    return results
