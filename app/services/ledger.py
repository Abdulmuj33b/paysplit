import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.financial import LedgerAccount, LedgerEntry, LedgerTransaction, Wallet


SYSTEM_ACCOUNTS = [
    {
        "account_code": "FLW_COLLECTION_CLEARING_NGN",
        "account_name": "Flutterwave Collection Clearing",
        "account_type": "asset",
        "currency": "NGN",
    },
    {
        "account_code": "BANK_PAYOUT_CLEARING_NGN",
        "account_name": "Bank Payout Clearing",
        "account_type": "asset",
        "currency": "NGN",
    },
    {
        "account_code": "BENEFICIARY_PAYOUT_PAYABLE_NGN",
        "account_name": "Beneficiary Payouts Payable",
        "account_type": "liability",
        "currency": "NGN",
    },
]


def ensure_system_accounts(db: Session) -> None:
    """Create required system accounts if they do not exist."""

    for account in SYSTEM_ACCOUNTS:
        statement = (
            insert(LedgerAccount)
            .values(id=uuid.uuid4(), **account)
            .on_conflict_do_nothing(
                index_elements=["account_code"]
            )
        )
        db.execute(statement)

    db.flush()


def ensure_user_wallet(
    db: Session,
    user_id: uuid.UUID,
    currency: str = "NGN",
    wallet_type: str = "primary",
) -> Wallet:
    """Create or retrieve a user's wallet and liability account."""

    if wallet_type not in ("primary", "savings"):
        raise ValueError("Unsupported wallet type.")

    account_code = (
        f"USER_WALLET_{user_id}_{currency}"
        if wallet_type == "primary"
        else f"USER_WALLET_{user_id}_{wallet_type}_{currency}"
    )

    account_statement = (
        insert(LedgerAccount)
        .values(
            id=uuid.uuid4(),
            account_code=account_code,
            account_name=f"User {wallet_type.title()} Wallet Liability {user_id}",
            account_type="liability",
            currency=currency,
        )
        .on_conflict_do_nothing(
            index_elements=["account_code"]
        )
    )

    db.execute(account_statement)

    account = db.scalar(
        select(LedgerAccount).where(
            LedgerAccount.account_code == account_code
        )
    )

    wallet_statement = (
        insert(Wallet)
        .values(
            id=uuid.uuid4(),
            user_id=user_id,
            ledger_account_id=account.id,
            wallet_type=wallet_type,
            currency=currency,
        )
        .on_conflict_do_nothing(
            index_elements=[
                "user_id",
                "wallet_type",
                "currency",
            ]
        )
    )

    db.execute(wallet_statement)

    wallet = db.scalar(
        select(Wallet).where(
            Wallet.user_id == user_id,
            Wallet.wallet_type == wallet_type,
            Wallet.currency == currency,
        )
    )

    db.flush()

    return wallet


def post_ledger_transaction(
    db: Session,
    reference: str,
    description: str,
    entries: list[dict],
) -> tuple:
    """
    Post a balanced double-entry transaction exactly once.

    Each entry must contain:
        account_id
        debit_kobo
        credit_kobo

    The caller controls commit and rollback.
    """

    if not reference or len(reference) > 100:
        raise ValueError("Invalid ledger transaction reference.")

    if not entries or len(entries) < 2:
        raise ValueError("At least two ledger entries are required.")

    total_debits = 0
    total_credits = 0

    for entry in entries:
        debit = entry["debit_kobo"]
        credit = entry["credit_kobo"]

        if not isinstance(debit, int) or not isinstance(credit, int):
            raise ValueError("Ledger amounts must be integers.")

        if debit < 0 or credit < 0:
            raise ValueError("Ledger amounts cannot be negative.")

        if (debit > 0) == (credit > 0):
            raise ValueError(
                "Each entry must contain either a debit or a credit."
            )

        total_debits += debit
        total_credits += credit

    if total_debits <= 0 or total_debits != total_credits:
        raise ValueError("Ledger transaction is not balanced.")

    statement = (
        insert(LedgerTransaction)
        .values(
            id=uuid.uuid4(),
            reference=reference,
            description=description,
            status="posted",
        )
        .on_conflict_do_nothing(
            index_elements=["reference"]
        )
        .returning(LedgerTransaction.id)
    )

    transaction_id = db.execute(statement).scalar_one_or_none()

    if transaction_id is None:
        existing = db.scalar(
            select(LedgerTransaction).where(
                LedgerTransaction.reference == reference
            )
        )
        return existing, False

    for entry in entries:
        db.add(
            LedgerEntry(
                transaction_id=transaction_id,
                account_id=entry["account_id"],
                debit_kobo=entry["debit_kobo"],
                credit_kobo=entry["credit_kobo"],
            )
        )

    db.flush()

    transaction = db.get(LedgerTransaction, transaction_id)

    return transaction, True



def get_wallet_balance(db: Session, wallet: Wallet) -> int:
    """Return a wallet's posted balance in kobo."""

    account = db.get(LedgerAccount, wallet.ledger_account_id)

    if not account:
        raise ValueError("Wallet ledger account not found.")

    if account.account_type != "liability":
        raise ValueError("Wallet account must be a liability account.")

    balance = db.scalar(
        select(
            func.coalesce(
                func.sum(
                    LedgerEntry.credit_kobo - LedgerEntry.debit_kobo
                ),
                0,
            )
        )
        .join(
            LedgerTransaction,
            LedgerEntry.transaction_id == LedgerTransaction.id,
        )
        .where(
            LedgerEntry.account_id == wallet.ledger_account_id,
            LedgerTransaction.status == "posted",
        )
    )

    return int(balance or 0)
