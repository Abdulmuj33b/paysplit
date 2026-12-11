from typing import Literal

from pydantic import BaseModel, Field


class KYCSubmission(BaseModel):
    document_type: Literal["NIN", "BVN"]
    document_number: str = Field(
        min_length=11,
        max_length=11,
        pattern=r"^[0-9]{11}$"
    )


class KYCStatusResponse(BaseModel):
    verification_status: str
    country_code: str
    provider: str | None = None
    provider_reference: str | None = None
