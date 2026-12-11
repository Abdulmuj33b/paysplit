"""add ledger account codes and wallet links

Revision ID: 610bdae0c301
Revises: 6a20a1dcaacc
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "610bdae0c301"
down_revision: Union[str, Sequence[str], None] = "6a20a1dcaacc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ledger_accounts",
        sa.Column("account_code", sa.String(60), nullable=False),
    )

    op.create_index(
        "ix_ledger_accounts_account_code",
        "ledger_accounts",
        ["account_code"],
        unique=True,
    )

    op.add_column(
        "wallets",
        sa.Column("ledger_account_id", sa.UUID(), nullable=False),
    )

    op.create_unique_constraint(
        "uq_wallet_user_type_currency",
        "wallets",
        ["user_id", "wallet_type", "currency"],
    )

    op.create_unique_constraint(
        "uq_wallet_ledger_account_id",
        "wallets",
        ["ledger_account_id"],
    )

    op.create_foreign_key(
        "fk_wallets_ledger_account_id_ledger_accounts",
        "wallets",
        "ledger_accounts",
        ["ledger_account_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_wallets_ledger_account_id_ledger_accounts",
        "wallets",
        type_="foreignkey",
    )

    op.drop_constraint(
        "uq_wallet_ledger_account_id",
        "wallets",
        type_="unique",
    )

    op.drop_constraint(
        "uq_wallet_user_type_currency",
        "wallets",
        type_="unique",
    )

    op.drop_column("wallets", "ledger_account_id")

    op.drop_index(
        "ix_ledger_accounts_account_code",
        table_name="ledger_accounts",
    )

    op.drop_column("ledger_accounts", "account_code")
