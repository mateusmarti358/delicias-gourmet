"""Adiciona método e estado do pagamento ao pedido."""

from alembic import op
import sqlalchemy as sa

revision = "b8c1d4e6f901"
down_revision = "a3e8f1b2c4d6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("payment_method", sa.String(length=20), nullable=False, server_default="dinheiro"))
    op.add_column("orders", sa.Column("payment_status", sa.String(length=24), nullable=False, server_default="na_retirada"))
    op.add_column("orders", sa.Column("pagbank_order_id", sa.String(length=64), nullable=True))
    op.add_column("orders", sa.Column("pagbank_charge_id", sa.String(length=64), nullable=True))
    op.add_column("orders", sa.Column("pix_copy_paste", sa.Text(), nullable=True))
    op.add_column("orders", sa.Column("pix_qr_code_url", sa.String(length=500), nullable=True))
    op.add_column("orders", sa.Column("pix_qr_code_base64", sa.Text(), nullable=True))
    op.add_column("orders", sa.Column("pix_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint("uq_orders_pagbank_order_id", "orders", ["pagbank_order_id"])
    op.alter_column("orders", "payment_method", server_default=None)
    op.alter_column("orders", "payment_status", server_default=None)


def downgrade() -> None:
    op.drop_constraint("uq_orders_pagbank_order_id", "orders", type_="unique")
    op.drop_column("orders", "pix_expires_at")
    op.drop_column("orders", "pix_qr_code_base64")
    op.drop_column("orders", "pix_qr_code_url")
    op.drop_column("orders", "pix_copy_paste")
    op.drop_column("orders", "pagbank_charge_id")
    op.drop_column("orders", "pagbank_order_id")
    op.drop_column("orders", "payment_status")
    op.drop_column("orders", "payment_method")
