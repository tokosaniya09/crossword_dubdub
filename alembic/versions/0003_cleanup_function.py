"""Cleanup authorization function

Revision ID: 0003_cleanup_function
Revises: 0002_snapshot_immutability
Create Date: 2027-01-02
"""
from alembic import op

revision = "0003_cleanup_function"
down_revision = "0002_snapshot_immutability"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION authorized_delete_expired_development_snapshot(p_snapshot_id uuid)
        RETURNS integer
        LANGUAGE plpgsql
        SECURITY DEFINER
        AS $$
        DECLARE
            snap_type VARCHAR(32);
            snap_expires TIMESTAMPTZ;
            ref_count INTEGER;
        BEGIN
            SELECT snapshot_type, expires_at INTO snap_type, snap_expires
            FROM news_snapshots WHERE id = p_snapshot_id;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Snapshot not found';
            END IF;
            IF snap_type <> 'development' THEN
                RAISE EXCEPTION 'Only expired development snapshots may be deleted';
            END IF;
            IF snap_expires IS NULL OR snap_expires >= NOW() THEN
                RAISE EXCEPTION 'Snapshot is not expired';
            END IF;
            SELECT count(*) INTO ref_count FROM puzzle_runs WHERE snapshot_id = p_snapshot_id;
            IF ref_count > 0 THEN
                RAISE EXCEPTION 'Snapshot is referenced by a puzzle run';
            END IF;
            -- Authorize this transaction's deletion.
            PERFORM set_config('app.cleanup_authorized', 'on', true);
            DELETE FROM news_snapshots WHERE id = p_snapshot_id;
            RETURN 1;
        END;
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS authorized_delete_expired_development_snapshot(uuid);")
