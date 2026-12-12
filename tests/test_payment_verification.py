import asyncio
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.api.payments import verify_collection
from app.integrations.flutterwave import flutterwave
from app.models.user import User
from app.models.payment import PaymentTransaction
from app.models.financial import LedgerTransaction
from app.services.ledger import (
    ensure_system_accounts,
    ensure_user_wallet,
    get_wallet_balance,
)


def prepare_pending_payment(db, purpose="salary"):
    user = User(
        auth_subject=f"test-{uuid.uuid4()}",
        email=f"{uuid.uuid4()}@example.test",
    )
    db.add(user)
    db.flush()

    ensure_system_accounts(db)
    wallet = ensure_user_wallet(db, user.id)

    payment = PaymentTransaction(
        user_id=user.id,
        provider="flutterwave",
        reference=f"PAY-{uuid.uuid4()}",
        idempotency_key=str(uuid.uuid4()),
        amount_kobo=100_000,
        currency="NGN",
        purpose=purpose,
        status="pending",
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    return user, payment, wallet


def provider_response(reference, amount=1000, currency="NGN"):
    return {
        "status": "success",
        "data": {
            "id": 123456,
            "tx_ref": reference,
            "status": "successful",
            "amount": amount,
            "currency": currency,
        },
    }


@pytest.mark.parametrize("purpose", ["salary", "wallet_funding"])
def test_successful_collection_credits_wallet(db, monkeypatch, purpose):
    user, payment, wallet = prepare_pending_payment(db, purpose)

    async def mock_verify(reference):
        return provider_response(reference)

    monkeypatch.setattr(
        flutterwave, "verify_by_reference", mock_verify
    )

    result = asyncio.run(
        verify_collection(payment.reference, db, user)
    )

    db.refresh(payment)

    assert result["status"] == "successful"
    assert payment.status == "successful"
    assert payment.purpose == purpose
    assert get_wallet_balance(db, wallet) == 100_000

    ledger = db.scalar(
        select(LedgerTransaction).where(
            LedgerTransaction.reference == f"PAYIN:{payment.reference}"
        )
    )
    assert ledger is not None


def test_duplicate_verification_does_not_duplicate_ledger(
    db, monkeypatch
):
    user, payment, wallet = prepare_pending_payment(db)

    async def mock_verify(reference):
        return provider_response(reference)

    monkeypatch.setattr(
        flutterwave, "verify_by_reference", mock_verify
    )

    asyncio.run(verify_collection(payment.reference, db, user))
    asyncio.run(verify_collection(payment.reference, db, user))

    count = db.scalar(
        select(func.count()).select_from(LedgerTransaction).where(
            LedgerTransaction.reference == f"PAYIN:{payment.reference}"
        )
    )

    assert count == 1
    assert get_wallet_balance(db, wallet) == 100_000


def test_wrong_amount_does_not_credit_wallet(db, monkeypatch):
    user, payment, wallet = prepare_pending_payment(db)

    async def mock_verify(reference):
        return provider_response(reference, amount=500)

    monkeypatch.setattr(
        flutterwave, "verify_by_reference", mock_verify
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(verify_collection(payment.reference, db, user))

    assert exc.value.status_code == 400
    assert get_wallet_balance(db, wallet) == 0

    db.refresh(payment)
    assert payment.status == "pending"


@pytest.mark.parametrize(
    "changes",
    [
        {"tx_ref": "WRONG-REFERENCE"},
        {"currency": "USD"},
        {"id": None},
    ],
)
def test_invalid_provider_details_do_not_credit_wallet(
    db, monkeypatch, changes
):
    user, payment, wallet = prepare_pending_payment(db)

    async def mock_verify(reference):
        response = provider_response(reference)
        response["data"].update(changes)
        return response

    monkeypatch.setattr(
        flutterwave, "verify_by_reference", mock_verify
    )

    with pytest.raises(HTTPException):
        asyncio.run(verify_collection(payment.reference, db, user))

    db.refresh(payment)
    assert payment.status == "pending"
    assert get_wallet_balance(db, wallet) == 0
