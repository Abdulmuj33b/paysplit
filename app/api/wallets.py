from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_authenticated_user
from app.database.connection import get_db
from app.models.financial import Wallet
from app.models.user import User
from app.schemas.wallet import WalletResponse
from app.services.ledger import get_wallet_balance


router = APIRouter(
    prefix="/api/v1/wallets",
    tags=["Wallets"],
)


@router.get("", response_model=list[WalletResponse])
def list_wallets(
    db: Session = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    if not user.is_active:
        from fastapi import HTTPException
        raise HTTPException(403, "Account is inactive.")

    wallets = db.scalars(
        select(Wallet).where(Wallet.user_id == user.id)
    ).all()

    results = []

    for wallet in wallets:
        balance_kobo = get_wallet_balance(db, wallet)

        results.append(
            WalletResponse(
                id=wallet.id,
                wallet_type=wallet.wallet_type,
                currency=wallet.currency,
                balance_kobo=balance_kobo,
                balance_naira=f"{Decimal(balance_kobo) / 100:.2f}",
            )
        )

    return results
