import asyncio
import uuid

import pytest
from sqlalchemy import select

from app.models.payout import BeneficiaryPayout
from app.services.salary_execution import execute_salary_split
from app.services.payout_execution import reconcile_payout
from app.integrations.flutterwave import flutterwave
from test_salary_execution import prepare_salary


def prepare_processing_payout(db):
    user, payment, _ = prepare_salary(
        db,
        with_beneficiary=True,
    )

    execute_salary_split(db, user.id, payment.id)

    payout = db.scalar(select(BeneficiaryPayout))
    payout.status = "processing"
    payout.provider_transaction_id = None
    db.commit()

    return payout


def transfer_record(payout, transfer_id="987654321"):
    return {
        "id": transfer_id,
        "reference": payout.reference,
        "amount": payout.amount_kobo // 100,
        "currency": "NGN",
        "account_number": payout.account_number,
        "bank_code": payout.bank_code,
        "status": "PENDING",
    }


def test_recovery_finds_transfer_by_reference(db, monkeypatch):
    payout = prepare_processing_payout(db)
    record = transfer_record(payout)

    async def fake_find(reference):
        assert reference == payout.reference
        return {"status": "success", "data": [record]}

    async def fake_verify(transfer_id):
        assert transfer_id == "987654321"
        return {"status": "success", "data": {"status": "PENDING"}}

    monkeypatch.setattr(
        flutterwave, "find_transfer_by_reference", fake_find
    )
    monkeypatch.setattr(flutterwave, "verify_transfer", fake_verify)

    result = asyncio.run(reconcile_payout(db, payout.id))

    db.refresh(payout)
    assert result["status"] == "processing"
    assert payout.provider_transaction_id == "987654321"
    assert payout.status == "processing"


def test_recovery_without_match_does_not_resubmit(db, monkeypatch):
    payout = prepare_processing_payout(db)

    async def fake_find(reference):
        return {"status": "success", "data": []}

    async def should_not_verify(transfer_id):
        pytest.fail("Verification must not run without a matching transfer.")

    monkeypatch.setattr(
        flutterwave, "find_transfer_by_reference", fake_find
    )
    monkeypatch.setattr(
        flutterwave, "verify_transfer", should_not_verify
    )

    result = asyncio.run(reconcile_payout(db, payout.id))

    db.refresh(payout)
    assert result["reconciliation"] == "transfer_not_found_yet"
    assert payout.provider_transaction_id is None
    assert payout.status == "processing"


def test_multiple_reference_matches_require_manual_reconciliation(
    db, monkeypatch
):
    payout = prepare_processing_payout(db)
    first = transfer_record(payout, "987654321")
    second = transfer_record(payout, "987654322")

    async def fake_find(reference):
        return {"status": "success", "data": [first, second]}

    monkeypatch.setattr(
        flutterwave, "find_transfer_by_reference", fake_find
    )

    with pytest.raises(ValueError, match="Multiple transfers"):
        asyncio.run(reconcile_payout(db, payout.id))


def test_mismatched_recovered_amount_is_rejected(db, monkeypatch):
    payout = prepare_processing_payout(db)
    record = transfer_record(payout)
    record["amount"] += 100

    async def fake_find(reference):
        return {"status": "success", "data": [record]}

    monkeypatch.setattr(
        flutterwave, "find_transfer_by_reference", fake_find
    )

    with pytest.raises(ValueError, match="amount"):
        asyncio.run(reconcile_payout(db, payout.id))
