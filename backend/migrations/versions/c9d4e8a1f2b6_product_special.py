"""campo para marcar produtos especiais

Revision ID: c9d4e8a1f2b6
Revises: f3a6c1d9b2e4
Create Date: 2026-11-30 18:10:00.000000
"""

from alembic import op

revision: str = "c9d4e8a1f2b6"
down_revision: str | None = "f3a6c1d9b2e4"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS special "
        "BOOLEAN NOT NULL DEFAULT false"
    )
    op.execute("ALTER TABLE products ALTER COLUMN special SET DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE products DROP COLUMN IF EXISTS special")
