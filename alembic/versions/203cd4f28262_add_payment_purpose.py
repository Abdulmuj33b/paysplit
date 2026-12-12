"""add payment purpose

Revision ID: 203cd4f28262
Revises: 0154058f8b23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "203cd4f28262"
down_revision: Union[str, Sequence[str], None] = "0154058f8b23"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "payment_transactions",
        sa.Column(
            "purpose",
            sa.String(length=30),
            nullable=False,
            server_default="salary",
        ),
    )

    op.create_check_constraint(
        "ck_payment_valid_purpose",
        "payment_transactions",
        "purpose IN ('salary', 'wallet_funding')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_payment_valid_purpose",
        "payment_transactions",
        type_="check",
    )
    op.drop_column("payment_transactions", "purpose")
