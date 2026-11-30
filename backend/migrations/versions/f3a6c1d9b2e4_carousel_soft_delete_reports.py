"""carrossel, exclusão lógica de produtos e ocultação de pedidos no relatório

Revision ID: f3a6c1d9b2e4
Revises: b8c1d4e6f901
Create Date: 2026-11-30 14:20:00.000000

As operações são idempotentes porque este banco de desenvolvimento já continha
parte desses objetos criados fora do Alembic (colunas `deleted_at`,
`report_excluded` e a tabela `carousel_images`). Assim a migração funciona tanto
em um banco antigo quanto em um banco criado do zero a partir do head anterior.
"""

from alembic import op

revision: str = "f3a6c1d9b2e4"
down_revision: str | None = "b8c1d4e6f901"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Exclusão lógica de produtos e pedidos.
    op.execute(
        "ALTER TABLE products ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ"
    )
    op.execute(
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ"
    )

    # Pedidos ocultos da planilha/relatório (continuam na aba Pedidos).
    op.execute(
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS report_excluded "
        "BOOLEAN NOT NULL DEFAULT false"
    )
    op.execute(
        "ALTER TABLE order_items ADD COLUMN IF NOT EXISTS report_excluded "
        "BOOLEAN NOT NULL DEFAULT false"
    )
    op.execute("ALTER TABLE orders ALTER COLUMN report_excluded SET DEFAULT false")
    op.execute(
        "ALTER TABLE order_items ALTER COLUMN report_excluded SET DEFAULT false"
    )

    # Slides do carrossel da página inicial / destaques.
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS carousel_images (
            id SERIAL PRIMARY KEY,
            carousel VARCHAR(16) NOT NULL,
            image VARCHAR(255) NOT NULL,
            caption VARCHAR(120),
            sort INTEGER NOT NULL,
            active BOOLEAN NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_carousel_images_order "
        "ON carousel_images (carousel, active, sort, id)"
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'ck_carousel_images_carousel'
            ) THEN
                ALTER TABLE carousel_images
                    ADD CONSTRAINT ck_carousel_images_carousel
                    CHECK (carousel IN ('hero', 'specials'));
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_carousel_images_order")
    op.execute("DROP TABLE IF EXISTS carousel_images")
    op.execute("ALTER TABLE order_items DROP COLUMN IF EXISTS report_excluded")
    op.execute("ALTER TABLE orders DROP COLUMN IF EXISTS report_excluded")
    op.execute("ALTER TABLE orders DROP COLUMN IF EXISTS deleted_at")
    op.execute("ALTER TABLE products DROP COLUMN IF EXISTS deleted_at")
