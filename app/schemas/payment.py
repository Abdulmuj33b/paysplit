from typing import Literal

from pydantic import BaseModel, Field


class CollectionRequest(BaseModel):
    amount_kobo: int = Field(gt=0)
    idempotency_key: str = Field(min_length=16, max_length=100)
    purpose: Literal["salary", "wallet_funding"] = "salary"


class CollectionResponse(BaseModel):
    reference: str
    amount_kobo: int
    currency: str
    status: str
    provider: str
    transfer_instructions: dict
