from uuid import UUID
from pydantic import BaseModel


class WalletResponse(BaseModel):
    id: UUID
    wallet_type: str
    currency: str
    balance_kobo: int
    balance_naira: str
