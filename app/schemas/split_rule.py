import uuid

from pydantic import BaseModel, Field, model_validator


class SplitRuleCreate(BaseModel):
    rule_name: str = Field(min_length=2, max_length=100)
    rule_type: str
    amount_kobo: int | None = Field(default=None, gt=0)
    percentage: int | None = Field(default=None, ge=1, le=100)
    beneficiary_id: uuid.UUID | None = None
    priority: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def validate_rule(self):
        if self.rule_type == "fixed":
            if self.amount_kobo is None or self.percentage is not None:
                raise ValueError(
                    "Fixed rules require amount_kobo only."
                )
        elif self.rule_type == "percentage":
            if self.percentage is None or self.amount_kobo is not None:
                raise ValueError(
                    "Percentage rules require percentage only."
                )
        else:
            raise ValueError("Rule type must be fixed or percentage.")

        return self


class SplitRuleUpdate(SplitRuleCreate):
    pass


class SplitRuleResponse(BaseModel):
    id: uuid.UUID
    rule_name: str
    rule_type: str
    amount_kobo: int | None
    percentage: int | None
    beneficiary_id: uuid.UUID | None
    priority: int

    model_config = {"from_attributes": True}
