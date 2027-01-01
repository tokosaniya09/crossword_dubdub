"""Snapshot immutability triggers

Revision ID: 0002_snapshot_immutability
Revises: 0001_initial_schema
Create Date: 2027-01-01

Adds PostgreSQL-level enforcement that completed news snapshots and their
articles cannot be modified through ordinary DML.
"""
from alembic import op

revision = "0002_snapshot_immutability"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Trigger: articles cannot be inserted/updated/deleted when parent snapshot
    # is completed.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_article_mutation_on_completed_snapshot()
        RETURNS TRIGGER AS $$
        DECLARE
            snap_status VARCHAR(32);
        BEGIN
            IF TG_OP = 'DELETE' THEN
                SELECT status INTO snap_status FROM news_snapshots WHERE id = OLD.snapshot_id;
            ELSE
                SELECT status INTO snap_status FROM news_snapshots WHERE id = NEW.snapshot_id;
            END IF;
            IF snap_status = 'completed' THEN
                RAISE EXCEPTION 'Cannot modify articles of a completed snapshot';
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_articles_immutable_on_completed
        BEFORE INSERT OR UPDATE OR DELETE ON articles
        FOR EACH ROW
        EXECUTE FUNCTION prevent_article_mutation_on_completed_snapshot();
        """
    )

    # Trigger: completed snapshot immutable fields cannot change; status cannot
    # regress from completed to pending/failed.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_completed_snapshot_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            IF OLD.status = 'completed' THEN
                IF NEW.status <> 'completed' THEN
                    RAISE EXCEPTION 'Completed snapshot status cannot change';
                END IF;
                IF NEW.puzzle_date <> OLD.puzzle_date
                   OR NEW.snapshot_type <> OLD.snapshot_type
                   OR NEW.experiment_id IS DISTINCT FROM OLD.experiment_id
                   OR NEW.round_number IS DISTINCT FROM OLD.round_number
                   OR NEW.ingestion_metadata IS DISTINCT FROM OLD.ingestion_metadata
                   OR NEW.created_at <> OLD.created_at THEN
                    RAISE EXCEPTION 'Completed snapshot is immutable';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_news_snapshots_immutable_on_completed
        BEFORE UPDATE ON news_snapshots
        FOR EACH ROW
        EXECUTE FUNCTION prevent_completed_snapshot_mutation();
        """
    )

    # Trigger: completed snapshots cannot be deleted (preserves source data).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_completed_snapshot_deletion()
        RETURNS TRIGGER AS $$
        BEGIN
            IF OLD.status = 'completed' THEN
                RAISE EXCEPTION 'Cannot delete a completed snapshot';
            END IF;
            RETURN OLD;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_news_snapshots_no_delete_completed
        BEFORE DELETE ON news_snapshots
        FOR EACH ROW
        EXECUTE FUNCTION prevent_completed_snapshot_deletion();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_news_snapshots_no_delete_completed ON news_snapshots;")
    op.execute("DROP FUNCTION IF EXISTS prevent_completed_snapshot_deletion();")
    op.execute("DROP TRIGGER IF EXISTS trg_news_snapshots_immutable_on_completed ON news_snapshots;")
    op.execute("DROP FUNCTION IF EXISTS prevent_completed_snapshot_mutation();")
    op.execute("DROP TRIGGER IF EXISTS trg_articles_immutable_on_completed ON articles;")
    op.execute("DROP FUNCTION IF EXISTS prevent_article_mutation_on_completed_snapshot();")
