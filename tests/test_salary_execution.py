import uuid

import pytest
from sqlalchemy import func, select

from app.models.user import User
from app.models.payment import PaymentTransaction
from app.models.financial import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
)
from app.models.beneficiary import Beneficiary
from app.models.split_rule import SplitRule
from app.models.kyc import KYCProfile
from app.models.payout import BeneficiaryPayout
from app.models.salary_cycle import SalaryCycle

from app.services.ledger import (
    ensure_system_accounts,
    ensure_user_wallet,
    get_wallet_balance,
    post_ledger_transaction,
)
from app.services.salary_execution import execute_salary_split


def prepare_salary(
    db,
    with_beneficiary=False,
    kyc_status="verified",
    amount_kobo=50_000_000,
):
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
        idempotency_key=str(uuid.uuid4()),
        provider="flutterwave",
        reference=f"SALARY-{uuid.uuid4()}",
        amount_kobo=amount_kobo,
        currency="NGN",
        status="successful",
    )
    db.add(payment)
    db.flush()

    collection = db.scalar(
        select(LedgerAccount).where(
            LedgerAccount.account_code == "FLW_COLLECTION_CLEARING_NGN"
        )
    )

    post_ledger_transaction(
        db,
        reference=f"TEST-COLLECTION:{payment.reference}",
        description="Test confirmed salary collection",
        entries=[
            {
                "account_id": collection.id,
                "debit_kobo": amount_kobo,
                "credit_kobo": 0,
            },
            {
                "account_id": wallet.ledger_account_id,
                "debit_kobo": 0,
                "credit_kobo": amount_kobo,
            },
        ],
    )

    savings_rule = SplitRule(
        user_id=user.id,
        rule_name="Savings",
        rule_type="fixed",
        amount_kobo=10_000_000,
        percentage=None,
        priority=1,
    )
    db.add(savings_rule)

    if with_beneficiary:
        beneficiary = Beneficiary(
            user_id=user.id,
            name="Test Beneficiary",
            bank_code="000",
            account_number="0000000000",
            account_name="Test Account",
            is_active=True,
        )
        db.add(beneficiary)
        db.flush()

        payout_rule = SplitRule(
            user_id=user.id,
            beneficiary_id=beneficiary.id,
            rule_name="Family",
            rule_type="fixed",
            amount_kobo=10_000_000,
            percentage=None,
            priority=2,
        )
        db.add(payout_rule)

        db.add(
            KYCProfile(
                user_id=user.id,
                country_code="NG",
                provider="dojah",
                verification_status=kyc_status,
            )
        )

    db.commit()

    return user, payment, wallet


def test_successful_salary_split(db):
    user, payment, primary_wallet = prepare_salary(
        db,
        with_beneficiary=True,
    )

    result = execute_salary_split(db, user.id, payment.id)

    assert result["status"] == "completed"
    assert result["total_allocated_kobo"] == 20_000_000
    assert result["remaining_kobo"] == 30_000_000
    assert result["payout_count"] == 1

    db.refresh(primary_wallet)

    savings_wallet = ensure_user_wallet(
        db,
        user.id,
        wallet_type="savings",
    )

    assert get_wallet_balance(db, primary_wallet) == 30_000_000
    assert get_wallet_balance(db, savings_wallet) == 10_000_000

    payout = db.scalar(select(BeneficiaryPayout))
    assert payout is not None
    assert payout.status == "pending"
    assert payout.amount_kobo == 10_000_000


def test_unverified_kyc_rejects_beneficiary_payout(db):
    user, payment, _ = prepare_salary(
        db,
        with_beneficiary=True,
        kyc_status="pending_liveness",
    )

    with pytest.raises(ValueError, match="KYC verification"):
        execute_salary_split(db, user.id, payment.id)

    assert db.scalar(
        select(SalaryCycle).where(
            SalaryCycle.payment_id == payment.id
        )
    ) is None

    assert db.scalar(select(BeneficiaryPayout)) is None


def test_insufficient_wallet_balance_rejects_execution(db):
    user, payment, wallet = prepare_salary(db)

    payable = db.scalar(
        select(LedgerAccount).where(
            LedgerAccount.account_code
            == "BENEFICIARY_PAYOUT_PAYABLE_NGN"
        )
    )

    post_ledger_transaction(
        db,
        reference=f"TEST-PRIOR-SPEND:{payment.reference}",
        description="Simulated previous wallet spending",
        entries=[
            {
                "account_id": wallet.ledger_account_id,
                "debit_kobo": 45_000_000,
                "credit_kobo": 0,
            },
            {
                "account_id": payable.id,
                "debit_kobo": 0,
                "credit_kobo": 45_000_000,
            },
        ],
    )
    db.commit()

    with pytest.raises(ValueError, match="Insufficient"):
        execute_salary_split(db, user.id, payment.id)

    assert db.scalar(
        select(SalaryCycle).where(
            SalaryCycle.payment_id == payment.id
        )
    ) is None


def test_duplicate_execution_does_not_duplicate_payouts(db):
    user, payment, _ = prepare_salary(
        db,
        with_beneficiary=True,
    )

    first = execute_salary_split(db, user.id, payment.id)
    second = execute_salary_split(db, user.id, payment.id)

    assert first["already_executed"] is False
    assert second["already_executed"] is True
    assert first["cycle_id"] == second["cycle_id"]

    payout_count = db.scalar(
        select(func.count()).select_from(BeneficiaryPayout)
    )
    assert payout_count == 1

    ledger_count = db.scalar(
        select(func.count()).select_from(LedgerTransaction).where(
            LedgerTransaction.reference
            == f"SALARY-SPLIT:{first['cycle_id']}"
        )
    )
    assert ledger_count == 1
