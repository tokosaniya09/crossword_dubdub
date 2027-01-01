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
            old_status VARCHAR(32);
            new_status VARCHAR(32);
        BEGIN
            IF TG_OP = 'DELETE' THEN
                SELECT status INTO old_status FROM news_snapshots WHERE id = OLD.snapshot_id;
                IF old_status = 'completed' THEN
                    RAISE EXCEPTION 'Cannot modify articles of a completed snapshot';
                END IF;
                RETURN OLD;
            ELSIF TG_OP = 'UPDATE' THEN
                SELECT status INTO old_status FROM news_snapshots WHERE id = OLD.snapshot_id;
                SELECT status INTO new_status FROM news_snapshots WHERE id = NEW.snapshot_id;
                IF old_status = 'completed' OR new_status = 'completed' THEN
                    RAISE EXCEPTION 'Cannot move an article into or out of a completed snapshot';
                END IF;
                RETURN NEW;
            ELSE
                SELECT status INTO new_status FROM news_snapshots WHERE id = NEW.snapshot_id;
                IF new_status = 'completed' THEN
                    RAISE EXCEPTION 'Cannot modify articles of a completed snapshot';
                END IF;
                RETURN NEW;
            END IF;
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

    # Trigger: snapshot deletion restricted to authorized cleanup process.
    # Ordinary DELETE on news_snapshots is blocked unless the session sets
    # the GUC app.cleanup_authorized = 'on' AND all retention rules hold:
    #   - snapshot must be development type with expires_at < NOW()
    #   - snapshot must not be referenced by any puzzle_run (FK RESTRICT enforces)
    #   - training/evaluation snapshots are never auto-deletable
    op.execute(
        """
        CREATE OR REPLACE FUNCTION restrict_snapshot_deletion()
        RETURNS TRIGGER AS $$
        BEGIN
            IF current_setting('app.cleanup_authorized', true) IS DISTINCT FROM 'on' THEN
                RAISE EXCEPTION 'Snapshot deletion requires authorized cleanup context';
            END IF;
            IF OLD.snapshot_type <> 'development' THEN
                RAISE EXCEPTION 'Only expired development snapshots may be deleted by cleanup';
            END IF;
            IF OLD.expires_at IS NULL OR OLD.expires_at >= NOW() THEN
                RAISE EXCEPTION 'Snapshot is not expired';
            END IF;
            -- puzzle_run FK ON DELETE RESTRICT already blocks referenced rows;
            -- explicit check for clarity.
            IF EXISTS (SELECT 1 FROM puzzle_runs WHERE snapshot_id = OLD.id) THEN
                RAISE EXCEPTION 'Snapshot is referenced by a puzzle run';
            END IF;
            RETURN OLD;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_news_snapshots_restrict_delete
        BEFORE DELETE ON news_snapshots
        FOR EACH ROW
        EXECUTE FUNCTION restrict_snapshot_deletion();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_news_snapshots_restrict_delete ON news_snapshots;")
    op.execute("DROP FUNCTION IF EXISTS restrict_snapshot_deletion();")
    op.execute("DROP TRIGGER IF EXISTS trg_news_snapshots_immutable_on_completed ON news_snapshots;")
    op.execute("DROP FUNCTION IF EXISTS prevent_completed_snapshot_mutation();")
    op.execute("DROP TRIGGER IF EXISTS trg_articles_immutable_on_completed ON articles;")
    op.execute("DROP FUNCTION IF EXISTS prevent_article_mutation_on_completed_snapshot();")
