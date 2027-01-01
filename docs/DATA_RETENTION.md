# Data Retention & Automated Cleanup Policy

## Overview
This document defines the centralized retention, expiration, and cleanup policies for news snapshots, articles, and audit logs.

---

## Retention Tiers

1.  **Temporary Development Snapshots** (`snapshot_type = 'development'`):
    *   **Retention Period**: Configurable via `DEV_SNAPSHOT_TTL_HOURS` (default: 24 hours).
    *   **Cleanup Action**: Automatically eligible for deletion after expiration, provided no active `puzzle_runs` reference them.

2.  **Training Snapshots** (`snapshot_type = 'training'`):
    *   **Retention Period**: Retained for the complete duration of the experiment (`experiment_runs`) and subsequent reproducibility analyses.
    *   **Cleanup Action**: Protected from automatic TTL deletion. Deleted only upon explicit administrative experiment archival.

3.  **Final Evaluation Snapshots** (`snapshot_type = 'evaluation'`):
    *   **Retention Period**: **Permanent retention**.
    *   **Cleanup Action**: Strictly protected from automatic cleanup. `expires_at` is set to `NULL`.

4.  **Active Puzzle Snapshots**:
    *   Any snapshot currently referenced by an active `puzzle_runs` record is **locked** against deletion, regardless of its type or expiration time.

---

## Automated Cleanup Service Workflow

The cleanup service (`src.cleanup`) executes the following idempotent steps:
1.  **Identify Expired Snapshots**: Queries snapshots where `expires_at < NOW()`, `snapshot_type = 'development'`, and no active `puzzle_runs` reference their `snapshot_id`.
2.  **Dry-Run Mode**: When invoked with `--dry-run`, logs the exact count and IDs of snapshots and articles that would be deleted without executing SQL mutations.
3.  **Execution & Cascade**: Executes deletion within a strict ACID database transaction. Foreign key cascade behavior (`ON DELETE CASCADE`) automatically removes associated `articles`.
4.  **Audit Logging**: Inserts a comprehensive audit record into `cleanup_logs`, recording execution timestamp, deleted counts, status (`'success'` or `'failed'`), and any error traces—ensuring statistics remain available even if cleanup fails midway.
