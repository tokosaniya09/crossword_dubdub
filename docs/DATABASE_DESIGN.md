# Database Design & Architecture

## Overview
The persistence layer is built on **Neon PostgreSQL**, using **SQLAlchemy 2.0 (ORM)** with **Alembic** for version-controlled schema migrations and **`psycopg` (v3)** as the database driver.

---

## Entity-Relationship Schema

### 1. `experiment_runs`
Tracks independent experiment training runs (e.g., a 5-round training session).
- `id`: `UUID` (Primary Key, default `gen_random_uuid()`)
- `experiment_name`: `VARCHAR(255)` (Non-nullable)
- `status`: `VARCHAR(32)` (Non-nullable: `'running'`, `'completed'`, `'failed'`)
- `created_at`: `TIMESTAMP WITH TIME ZONE` (Default `NOW()`)
- `completed_at`: `TIMESTAMP WITH TIME ZONE` (Nullable)
- `metadata_json`: `JSONB` (Stores hyper-parameters, experiment configuration)

### 2. `news_snapshots`
Represents the reproducible news dataset used for a specific puzzle date or experiment round.
- `id`: `UUID` (Primary Key, default `gen_random_uuid()`)
- `puzzle_date`: `Date` (Indexed, non-nullable)
- `snapshot_type`: `VARCHAR(32)` (Non-nullable: `'development'`, `'training'`, `'evaluation'`)
- `status`: `VARCHAR(32)` (Non-nullable: `'pending'`, `'completed'`, `'failed'`)
- `experiment_id`: `UUID` (Nullable, foreign key referencing `experiment_runs.id`, `ON DELETE SET NULL`)
- `round_number`: `INTEGER` (Nullable; specifies which training round this snapshot belongs to)
- `created_at`: `TIMESTAMP WITH TIME ZONE` (Default `NOW()`)
- `expires_at`: `TIMESTAMP WITH TIME ZONE` (Nullable; used for TTL expiration on development snapshots)
- `ingestion_metadata`: `JSONB` (Stores raw search queries, article counts, extraction logs)

### 3. `articles`
Stores verified news articles belonging to a specific news snapshot.
- `id`: `UUID` (Primary Key)
- `snapshot_id`: `UUID` (Non-nullable, foreign key referencing `news_snapshots.id`, `ON DELETE CASCADE`)
- `title`: `TEXT` (Non-nullable)
- `canonical_url`: `TEXT` (Non-nullable)
- `source_name`: `VARCHAR(255)`
- `publication_datetime`: `TIMESTAMP WITH TIME ZONE`
- `publication_timezone`: `VARCHAR(64)`
- `topic`: `VARCHAR(32)` (Non-nullable: `'sports'`, `'entertainment'`, `'current_affairs'`, `'other'`)
- `extracted_content`: `TEXT`
- `content_hash`: `VARCHAR(64)` (SHA-256 hash for deduplication)
- `extraction_status`: `VARCHAR(32)` (e.g., `'success'`, `'failed'`)
- `created_at`: `TIMESTAMP WITH TIME ZONE` (Default `NOW()`)

*Constraints*:
- Unique composite index on `(snapshot_id, canonical_url)` to prevent duplicate articles within the same snapshot.
- Index on `snapshot_id` and `topic`.

### 4. `puzzle_runs`
Tracks specific crossword puzzle executions, binding them to a news snapshot and ensuring shared context across all player personas and the creator.
- `id`: `UUID` (Primary Key)
- `snapshot_id`: `UUID` (Non-nullable, foreign key referencing `news_snapshots.id`, `ON DELETE RESTRICT` — prevents snapshot deletion while a puzzle run references it)
- `puzzle_id`: `VARCHAR(128)` (Non-nullable, unique identifier for the puzzle)
- `status`: `VARCHAR(32)` (Non-nullable: `'generated'`, `'evaluating'`, `'completed'`)
- `grid_data`: `JSONB` (Stores the 9x9 grid layout and word placements)
- `evaluation_results`: `JSONB` (Stores results for all three player personas sharing this snapshot)
- `created_at`: `TIMESTAMP WITH TIME ZONE` (Default `NOW()`)

### 5. `cleanup_logs`
Records audit logs of automated or manual data retention cleanup operations.
- `id`: `UUID` (Primary Key)
- `executed_at`: `TIMESTAMP WITH TIME ZONE` (Default `NOW()`)
- `is_dry_run`: `BOOLEAN` (Non-nullable)
- `status`: `VARCHAR(32)` (Non-nullable: `'success'`, `'failed'`)
- `deleted_snapshots_count`: `INTEGER` (Default `0`)
- `deleted_articles_count`: `INTEGER` (Default `0`)
- `error_message`: `TEXT` (Nullable; records error traces if cleanup fails)
- `execution_metadata`: `JSONB` (Stores detailed logs of deleted IDs)

---

## Snapshot Immutability & Database-Level Enforcement

To guarantee snapshot immutability once marked as `'completed'`:
1.  **Application-Level Check**: ORM write operations verify `snapshot.status == 'completed'` and raise an exception if modifications are attempted.
2.  **Database-Level Enforcement (Trigger)**:
    A PostgreSQL trigger function prevents any `UPDATE` or `DELETE` on the `articles` table or immutable fields of `news_snapshots` when `status = 'completed'`.
    *Permitted operations on completed snapshots*: Reading records, marking `expires_at` (for retention extension), or cascading deletion via explicit cleanup routines when criteria are met.

---

Query protection ensures that snapshots currently referenced by active `puzzle_runs` can never be deleted by cleanup jobs (enforced via foreign key protection `ON DELETE RESTRICT` and active reference checks).
