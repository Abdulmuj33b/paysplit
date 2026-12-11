import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.beneficiary import Beneficiary
from app.models.financial import LedgerAccount, Wallet
from app.models.kyc import KYCProfile
from app.models.payment import PaymentTransaction
from app.models.payout import BeneficiaryPayout
from app.models.salary_cycle import SalaryCycle
from app.models.split_rule import SplitRule

from app.services.ledger import (
    ensure_system_accounts,
    ensure_user_wallet,
    get_wallet_balance,
    post_ledger_transaction,
)
from app.services.salary_split import calculate_allocations


def execute_salary_split(
    db: Session,
    user_id: uuid.UUID,
    payment_id: uuid.UUID,
) -> dict:
    """
    Execute allocations against an already-confirmed collection payment.

    The caller must not commit or perform other writes in this session
    before calling this function.
    """

    try:
        payment = db.scalar(
            select(PaymentTransaction)
            .where(
                PaymentTransaction.id == payment_id,
                PaymentTransaction.user_id == user_id,
            )
            .with_for_update()
        )

        if not payment:
            raise ValueError("Payment not found.")

        if payment.status != "successful":
            raise ValueError("Only successful payments can be split.")

        if payment.currency != "NGN":
            raise ValueError("Only NGN salary payments are supported.")

        existing_cycle = db.scalar(
            select(SalaryCycle).where(
                SalaryCycle.payment_id == payment.id
            )
        )

        if existing_cycle:
            return {
                "cycle_id": str(existing_cycle.id),
                "cycle_reference": existing_cycle.cycle_reference,
                "status": existing_cycle.status,
                "salary_kobo": existing_cycle.salary_kobo,
                "total_allocated_kobo": existing_cycle.total_allocated_kobo,
                "remaining_kobo": existing_cycle.remaining_kobo,
                "already_executed": True,
            }

        primary_wallet = db.scalar(
            select(Wallet)
            .where(
                Wallet.user_id == user_id,
                Wallet.wallet_type == "primary",
                Wallet.currency == payment.currency,
            )
            .with_for_update()
        )

        if not primary_wallet:
            raise ValueError("Primary wallet not found.")

        rules = list(
            db.scalars(
                select(SplitRule).where(
                    SplitRule.user_id == user_id
                )
            ).all()
        )

        calculation = calculate_allocations(
            payment.amount_kobo,
            rules,
        )

        allocations = calculation["allocations"]

        if not allocations:
            raise ValueError("No positive salary allocations are configured.")

        beneficiary_ids = {
            item["beneficiary_id"]
            for item in allocations
            if item["destination"] == "beneficiary"
        }

        beneficiaries = {}

        if beneficiary_ids:
            kyc = db.scalar(
                select(KYCProfile).where(
                    KYCProfile.user_id == user_id
                )
            )

            if not kyc or kyc.verification_status != "verified":
                raise ValueError(
                    "KYC verification is required before beneficiary payouts."
                )

            beneficiaries = {
                item.id: item
                for item in db.scalars(
                    select(Beneficiary).where(
                        Beneficiary.id.in_(beneficiary_ids),
                        Beneficiary.user_id == user_id,
                        Beneficiary.is_active.is_(True),
                    )
                ).all()
            }

            if len(beneficiaries) != len(beneficiary_ids):
                raise ValueError(
                    "One or more beneficiaries are inactive or do not belong to this user."
                )

        available_balance = get_wallet_balance(db, primary_wallet)

        if available_balance < calculation["total_allocated_kobo"]:
            raise ValueError(
                "Insufficient primary wallet balance for salary allocations."
            )

        ensure_system_accounts(db)

        payable_account = db.scalar(
            select(LedgerAccount).where(
                LedgerAccount.account_code
                == "BENEFICIARY_PAYOUT_PAYABLE_NGN"
            )
        )

        if not payable_account:
            raise ValueError("Beneficiary payout payable account not found.")

        cycle = SalaryCycle(
            user_id=user_id,
            payment_id=payment.id,
            cycle_reference=payment.reference,
            salary_kobo=payment.amount_kobo,
            total_allocated_kobo=calculation["total_allocated_kobo"],
            remaining_kobo=calculation["remaining_kobo"],
            status="processing",
        )

        db.add(cycle)
        db.flush()

        savings_total = sum(
            item["amount_kobo"]
            for item in allocations
            if item["destination"] == "savings"
        )

        payout_total = sum(
            item["amount_kobo"]
            for item in allocations
            if item["destination"] == "beneficiary"
        )

        entries = [
            {
                "account_id": primary_wallet.ledger_account_id,
                "debit_kobo": calculation["total_allocated_kobo"],
                "credit_kobo": 0,
            }
        ]

        if savings_total:
            savings_wallet = ensure_user_wallet(
                db,
                user_id=user_id,
                currency=payment.currency,
                wallet_type="savings",
            )

            entries.append({
                "account_id": savings_wallet.ledger_account_id,
                "debit_kobo": 0,
                "credit_kobo": savings_total,
            })

        if payout_total:
            entries.append({
                "account_id": payable_account.id,
                "debit_kobo": 0,
                "credit_kobo": payout_total,
            })

        ledger_transaction, created = post_ledger_transaction(
            db,
            reference=f"SALARY-SPLIT:{cycle.id}",
            description=f"Salary allocation for {payment.reference}",
            entries=entries,
        )

        if not created:
            raise ValueError(
                "Salary split ledger reference already exists. Manual reconciliation required."
            )

        for item in allocations:
            if item["destination"] != "beneficiary":
                continue

            beneficiary = beneficiaries[item["beneficiary_id"]]

            db.add(
                BeneficiaryPayout(
                    salary_cycle_id=cycle.id,
                    split_rule_id=item["rule_id"],
                    beneficiary_id=beneficiary.id,
                    amount_kobo=item["amount_kobo"],
                    bank_code=beneficiary.bank_code,
                    account_number=beneficiary.account_number,
                    account_name=beneficiary.account_name,
                    provider="flutterwave",
                    reference=(
                        f"PAYOUT:{cycle.id}:{item['rule_id']}"
                    ),
                    status="pending",
                )
            )

        cycle.status = "completed"
        cycle.executed_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(cycle)

        return {
            "cycle_id": str(cycle.id),
            "cycle_reference": cycle.cycle_reference,
            "status": cycle.status,
            "salary_kobo": cycle.salary_kobo,
            "total_allocated_kobo": cycle.total_allocated_kobo,
            "remaining_kobo": cycle.remaining_kobo,
            "payout_count": len([
                item for item in allocations
                if item["destination"] == "beneficiary"
            ]),
            "ledger_reference": ledger_transaction.reference,
            "already_executed": False,
        }

    except Exception:
        db.rollback()
        raise
