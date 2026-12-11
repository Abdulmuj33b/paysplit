import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    JSON,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


class BeneficiaryPayout(Base):
    __tablename__ = "beneficiary_payouts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    salary_cycle_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("salary_cycles.id"),
        nullable=False,
        index=True,
    )

    split_rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("split_rules.id"),
        nullable=False,
    )

    beneficiary_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("beneficiaries.id"),
        nullable=False,
    )

    amount_kobo: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    bank_code: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    account_number: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    account_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    provider: Mapped[str] = mapped_column(
        String(30),
        default="flutterwave",
        nullable=False,
    )

    reference: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )

    provider_transaction_id: Mapped[str | None] = mapped_column(
        String(100),
        unique=True,
        nullable=True,
    )

    provider_response: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "salary_cycle_id",
            "split_rule_id",
            name="uq_payout_cycle_split_rule",
        ),
        CheckConstraint(
            "amount_kobo > 0",
            name="ck_payout_positive_amount",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'successful', 'failed')",
            name="ck_payout_valid_status",
        ),
    )
