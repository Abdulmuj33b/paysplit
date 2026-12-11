from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_authenticated_user
from app.database.connection import get_db
from app.models.financial import (
    LedgerEntry,
    LedgerTransaction,
    Wallet,
)
from app.models.user import User
from app.schemas.transaction import WalletTransactionResponse


router = APIRouter(
    prefix="/api/v1/wallets",
    tags=["Wallet Transactions"],
)


@router.get("/transactions", response_model=list[WalletTransactionResponse])
def wallet_transactions(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    if not user.is_active:
        from fastapi import HTTPException
        raise HTTPException(403, "Account is inactive.")

    wallet_accounts = select(Wallet.ledger_account_id).where(
        Wallet.user_id == user.id
    )

    statement = (
        select(LedgerEntry, LedgerTransaction)
        .join(
            LedgerTransaction,
            LedgerEntry.transaction_id == LedgerTransaction.id,
        )
        .where(
            LedgerEntry.account_id.in_(wallet_accounts),
            LedgerTransaction.status == "posted",
        )
        .order_by(
            LedgerTransaction.created_at.desc(),
            LedgerTransaction.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    rows = db.execute(statement).all()

    results = []

    for entry, transaction in rows:
        is_credit = entry.credit_kobo > 0
        amount_kobo = entry.credit_kobo if is_credit else entry.debit_kobo

        results.append(
            WalletTransactionResponse(
                id=transaction.id,
                reference=transaction.reference,
                description=transaction.description,
                transaction_type="credit" if is_credit else "debit",
                amount_kobo=amount_kobo,
                amount_naira=f"{Decimal(amount_kobo) / 100:.2f}",
                created_at=transaction.created_at,
            )
        )

    return results
