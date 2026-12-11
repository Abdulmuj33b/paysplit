import asyncio
import pytest
from sqlalchemy import select

from app.models.payout import BeneficiaryPayout
from app.models.financial import LedgerTransaction
from app.services.salary_execution import execute_salary_split
from app.services.payout_execution import reconcile_payout
from app.integrations.flutterwave import flutterwave
from test_salary_execution import prepare_salary


def prepare_payout(db):
    user, payment, _ = prepare_salary(db, with_beneficiary=True)
    execute_salary_split(db, user.id, payment.id)

    payout = db.scalar(select(BeneficiaryPayout))
    payout.status = "processing"
    payout.provider_transaction_id = "987654321"
    db.commit()
    return payout


def verified_response(payout, **overrides):
    data = {
        "id": "987654321",
        "reference": payout.reference,
        "amount": payout.amount_kobo // 100,
        "currency": "NGN",
        "account_number": payout.account_number,
        "bank_code": payout.bank_code,
        "status": "SUCCESSFUL",
    }
    data.update(overrides)
    return {"status": "success", "data": data}


def mock_verification(monkeypatch, response):
    async def fake_verify(transfer_id):
        assert transfer_id == "987654321"
        return response

    monkeypatch.setattr(flutterwave, "verify_transfer", fake_verify)


def test_matching_successful_transfer_settles(db, monkeypatch):
    payout = prepare_payout(db)
    mock_verification(monkeypatch, verified_response(payout))

    result = asyncio.run(reconcile_payout(db, payout.id))

    db.refresh(payout)
    assert result["status"] == "successful"
    assert payout.status == "successful"


@pytest.mark.parametrize(
    "field,value",
    [
        ("amount", 999999),
        ("account_number", "1111111111"),
        ("reference", "WRONG-REFERENCE"),
        ("bank_code", "999"),
        ("currency", "USD"),
        ("id", "123456789"),
    ],
)
def test_mismatched_successful_transfer_is_rejected(
    db, monkeypatch, field, value
):
    payout = prepare_payout(db)
    response = verified_response(payout, **{field: value})
    mock_verification(monkeypatch, response)

    with pytest.raises(ValueError, match="does not match payout"):
        asyncio.run(reconcile_payout(db, payout.id))

    db.refresh(payout)
    assert payout.status == "processing"

    settlement = db.scalar(
        select(LedgerTransaction).where(
            LedgerTransaction.reference == f"PAYOUT-SETTLEMENT:{payout.id}"
        )
    )
    assert settlement is None


def test_matching_failed_transfer_marks_payout_failed(db, monkeypatch):
    payout = prepare_payout(db)
    mock_verification(
        monkeypatch,
        verified_response(payout, status="FAILED"),
    )

    result = asyncio.run(reconcile_payout(db, payout.id))

    db.refresh(payout)
    assert result["status"] == "failed"
    assert payout.status == "failed"
