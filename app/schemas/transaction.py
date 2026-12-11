from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class WalletTransactionResponse(BaseModel):
    id: UUID
    reference: str
    description: str
    transaction_type: str
    amount_kobo: int
    amount_naira: str
    created_at: datetime
