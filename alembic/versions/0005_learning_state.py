"""Add learning_state JSONB column to experiment_runs

Revision ID: 0005_learning_state
Revises: 0004_cleanup_auth_hardening
Create Date: 2027-01-03
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_learning_state"
down_revision = "0004_cleanup_auth_hardening"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "experiment_runs",
        sa.Column("learning_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("experiment_runs", "learning_state")
