import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


class SplitRule(Base):
    __tablename__ = "split_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    beneficiary_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("beneficiaries.id"),
        nullable=True
    )

    rule_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    rule_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    amount_kobo: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True
    )

    percentage: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True
    )

    priority: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "rule_type IN ('fixed', 'percentage')",
            name="ck_split_rule_type"
        ),
        CheckConstraint(
            "(rule_type = 'fixed' AND amount_kobo > 0 "
            "AND percentage IS NULL) OR "
            "(rule_type = 'percentage' AND percentage > 0 "
            "AND percentage <= 100 AND amount_kobo IS NULL)",
            name="ck_split_rule_value"
        ),
    )
