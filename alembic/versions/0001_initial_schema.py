"""Initial schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2027-01-01

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "experiment_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("experiment_name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=True),
        sa.CheckConstraint("status IN ('pending','running','completed','failed')", name="ck_experiment_status"),
    )

    op.create_table(
        "news_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("puzzle_date", sa.Date(), nullable=False),
        sa.Column("snapshot_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("experiment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("experiment_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("round_number", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ingestion_metadata", postgresql.JSONB(), nullable=True),
        sa.CheckConstraint("snapshot_type IN ('development','training','evaluation')", name="ck_snapshot_type"),
        sa.CheckConstraint("status IN ('pending','completed','failed')", name="ck_snapshot_status"),
    )
    op.create_index("ix_news_snapshots_puzzle_date", "news_snapshots", ["puzzle_date"])
    op.create_index("ix_news_snapshots_experiment_id", "news_snapshots", ["experiment_id"])

    op.create_table(
        "articles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("snapshot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("news_snapshots.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("canonical_url", sa.Text(), nullable=False),
        sa.Column("source_name", sa.String(255), nullable=True),
        sa.Column("publication_datetime", sa.DateTime(timezone=True), nullable=True),
        sa.Column("publication_timezone", sa.String(64), nullable=True),
        sa.Column("topic", sa.String(32), nullable=False),
        sa.Column("extracted_content", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=True),
        sa.Column("extraction_status", sa.String(32), nullable=False, server_default="success"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("snapshot_id", "canonical_url", name="uq_article_snapshot_url"),
        sa.CheckConstraint("topic IN ('sports','entertainment','current_affairs','other')", name="ck_article_topic"),
        sa.CheckConstraint("extraction_status IN ('success','failed')", name="ck_article_extraction_status"),
    )
    op.create_index("ix_articles_snapshot_id", "articles", ["snapshot_id"])
    op.create_index("ix_articles_publication_datetime", "articles", ["publication_datetime"])
    op.create_index("ix_articles_topic", "articles", ["topic"])

    op.create_table(
        "puzzle_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("snapshot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("news_snapshots.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("experiment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("experiment_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("puzzle_id", sa.String(128), nullable=False, unique=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="generated"),
        sa.Column("creator_version", sa.String(64), nullable=True),
        sa.Column("puzzle_config", postgresql.JSONB(), nullable=True),
        sa.Column("grid_data", postgresql.JSONB(), nullable=True),
        sa.Column("evaluation_results", postgresql.JSONB(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('generated','evaluating','completed')", name="ck_puzzle_status"),
    )
    op.create_index("ix_puzzle_runs_snapshot_id", "puzzle_runs", ["snapshot_id"])
    op.create_index("ix_puzzle_runs_experiment_id", "puzzle_runs", ["experiment_id"])

    op.create_table(
        "cleanup_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("execution_duration_ms", sa.Integer(), nullable=True),
        sa.Column("is_dry_run", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("status", sa.String(32), nullable=False, server_default="success"),
        sa.Column("deleted_snapshots_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deleted_articles_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("execution_metadata", postgresql.JSONB(), nullable=True),
        sa.CheckConstraint("status IN ('success','failed')", name="ck_cleanup_status"),
    )


def downgrade() -> None:
    op.drop_table("cleanup_logs")
    op.drop_table("puzzle_runs")
    op.drop_table("articles")
    op.drop_table("news_snapshots")
    op.drop_table("experiment_runs")
