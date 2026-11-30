"""pedidos ocultos apenas na aba Pedidos

Revision ID: e4a7b2c9d1f3
Revises: c9d4e8a1f2b6
Create Date: 2026-11-30 16:10:00.000000

Operações idempotentes: a coluna pode já existir em bancos de desenvolvimento
alterados fora do Alembic.
"""

from alembic import op

revision: str = "e4a7b2c9d1f3"
down_revision: str | None = "c9d4e8a1f2b6"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Oculta o pedido somente na aba Pedidos (concluídos/cancelados); a
    # planilha/relatório administrativo continua contando o pedido.
    op.execute(
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS hidden_from_orders "
        "BOOLEAN NOT NULL DEFAULT false"
    )
    op.execute(
        "ALTER TABLE orders ALTER COLUMN hidden_from_orders SET DEFAULT false"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE orders DROP COLUMN IF EXISTS hidden_from_orders")
