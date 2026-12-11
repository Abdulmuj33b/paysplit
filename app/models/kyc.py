import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


class KYCProfile(Base):
    __tablename__ = "kyc_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
        unique=True,
        index=True
    )

    country_code: Mapped[str] = mapped_column(
        String(2),
        default="NG",
        nullable=False
    )

    provider: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True
    )

    provider_reference: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    verification_status: Mapped[str] = mapped_column(
        String(30),
        default="unverified",
        nullable=False
    )
