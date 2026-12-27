"""Add condensed_at and condense_error to episodic_items

Revision ID: episodic_condensed_001
Revises: perf_indexes_001
Create Date: 2026-12-27

"""
from alembic import op
import sqlalchemy as sa

revision = "episodic_condensed_001"
down_revision = "perf_indexes_001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "episodic_items",
        sa.Column("condensed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "episodic_items",
        sa.Column("condense_error", sa.Text(), nullable=True),
    )
    op.execute(
        "CREATE INDEX ix_episodic_items_project_uncondensed "
        "ON episodic_items (project_id) WHERE condensed_at IS NULL"
    )


def downgrade():
    op.execute("DROP INDEX IF EXISTS ix_episodic_items_project_uncondensed")
    op.drop_column("episodic_items", "condense_error")
    op.drop_column("episodic_items", "condensed_at")