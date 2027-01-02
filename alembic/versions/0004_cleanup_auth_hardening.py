"""Cleanup authorization hardening

Revision ID: 0004_cleanup_auth_hardening
Revises: 0003_cleanup_function
Create Date: 2027-01-03
"""
from alembic import op

revision = "0004_cleanup_auth_hardening"
down_revision = "0003_cleanup_function"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Revoke unrestricted execution from PUBLIC.
    op.execute("REVOKE EXECUTE ON FUNCTION authorized_delete_expired_development_snapshot(uuid) FROM PUBLIC;")
    # Schema-qualify references and set a safe search_path.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION authorized_delete_expired_development_snapshot(p_snapshot_id uuid)
        RETURNS integer
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
        DECLARE
            snap_type VARCHAR(32);
            snap_expires TIMESTAMPTZ;
            ref_count INTEGER;
        BEGIN
            SELECT snapshot_type, expires_at INTO snap_type, snap_expires
            FROM public.news_snapshots WHERE id = p_snapshot_id;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Snapshot not found';
            END IF;
            IF snap_type <> 'development' THEN
                RAISE EXCEPTION 'Only expired development snapshots may be deleted';
            END IF;
            IF snap_expires IS NULL OR snap_expires >= NOW() THEN
                RAISE EXCEPTION 'Snapshot is not expired';
            END IF;
            SELECT count(*) INTO ref_count FROM public.puzzle_runs WHERE snapshot_id = p_snapshot_id;
            IF ref_count > 0 THEN
                RAISE EXCEPTION 'Snapshot is referenced by a puzzle run';
            END IF;
            PERFORM set_config('app.cleanup_authorized', 'on', true);
            DELETE FROM public.news_snapshots WHERE id = p_snapshot_id;
            RETURN 1;
        END;
        $$;
        """
    )
    # Grant execution to cleanup role if it exists; otherwise PUBLIC-less default.
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cleanup_role') THEN GRANT EXECUTE ON FUNCTION authorized_delete_expired_development_snapshot(uuid) TO cleanup_role; END IF; END $$;"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS authorized_delete_expired_development_snapshot(uuid);")