import uuid

from pydantic import BaseModel, Field


class BeneficiaryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    bank_code: str = Field(min_length=1, max_length=20)
    account_number: str = Field(min_length=10, max_length=20)
    account_name: str = Field(min_length=2, max_length=120)


class BeneficiaryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    bank_code: str | None = Field(default=None, max_length=20)
    account_number: str | None = Field(default=None, max_length=20)
    account_name: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None


class BeneficiaryResponse(BaseModel):
    id: uuid.UUID
    name: str
    bank_code: str
    account_number_last4: str
    is_active: bool
