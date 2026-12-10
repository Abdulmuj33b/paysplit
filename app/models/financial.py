import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


class Wallet(Base):
    __tablename__ = "wallets"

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

    wallet_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        default="NGN",
        nullable=False
    )


class LedgerAccount(Base):
    __tablename__ = "ledger_accounts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    account_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    account_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        default="NGN",
        nullable=False
    )


class LedgerTransaction(Base):
    __tablename__ = "ledger_transactions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    reference: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True
    )

    description: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="posted",
        nullable=False
    )


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ledger_transactions.id"),
        nullable=False,
        index=True
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ledger_accounts.id"),
        nullable=False,
        index=True
    )

    debit_kobo: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        nullable=False
    )

    credit_kobo: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "debit_kobo >= 0 AND credit_kobo >= 0",
            name="ck_ledger_nonnegative"
        ),
        CheckConstraint(
            "(debit_kobo > 0 AND credit_kobo = 0) OR "
            "(credit_kobo > 0 AND debit_kobo = 0)",
            name="ck_ledger_single_sided"
        ),
    )
