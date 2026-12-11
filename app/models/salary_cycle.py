import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


class SalaryCycle(Base):
    __tablename__ = "salary_cycles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("payment_transactions.id"),
        nullable=False,
        unique=True,
    )

    cycle_reference: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    salary_kobo: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    total_allocated_kobo: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        nullable=False,
    )

    remaining_kobo: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    executed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "cycle_reference",
            name="uq_salary_cycle_user_reference",
        ),
        CheckConstraint(
            "salary_kobo > 0",
            name="ck_salary_cycle_positive_salary",
        ),
        CheckConstraint(
            "total_allocated_kobo >= 0 AND remaining_kobo >= 0",
            name="ck_salary_cycle_nonnegative_amounts",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_salary_cycle_status",
        ),
    )
