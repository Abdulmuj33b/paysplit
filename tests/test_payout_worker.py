import pytest
from sqlalchemy.orm import Session

from app.models.payout import BeneficiaryPayout
from app.scheduler.worker import run_payout_reconciliation_batch
from test_payout_reconciliation import prepare_processing_payout


def test_worker_reconciles_processing_payout(db, monkeypatch):
    payout = prepare_processing_payout(db)
    calls = []

    async def fake_reconcile(session, payout_id):
        calls.append(payout_id)
        return {
            "payout_id": str(payout_id),
            "status": "processing",
            "reconciliation": "transfer_not_found_yet",
        }

    monkeypatch.setattr(
        "app.scheduler.worker.reconcile_payout",
        fake_reconcile,
    )

    def session_factory():
        return Session(
            bind=db.get_bind(),
            join_transaction_mode="create_savepoint",
        )

    result = __import__("asyncio").run(
        run_payout_reconciliation_batch(
            session_factory=session_factory,
        )
    )

    assert result["found"] == 1
    assert result["processed"] == 1
    assert result["failed"] == 0
    assert len(calls) == 1
    assert calls[0] == payout.id


def test_worker_rejects_invalid_batch_size():
    import asyncio

    with pytest.raises(ValueError, match="Batch size"):
        asyncio.run(
            run_payout_reconciliation_batch(batch_size=0)
        )
