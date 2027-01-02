# Development Log

## [2027-01-01] Crossword Engine Comprehensive Hardening

### Issue 1: Global search budget across combinations
- **Date**: 2027-01-01
- **Phase**: Crossword Engine Hardening
- **File**: `src/crossword_engine.py`
- **Function**: `solve`, `_backtrack`
- **Root cause**: `max_attempts` counter was reset or checked per combination, allowing `itertools.combinations` to test numerous candidate sets even after the global search budget was exhausted.
- **Solution**: Shared `self.attempts` globally across all combination iterations in `solve()`. Checked `if self.attempts >= max_attempts:` before exploring new combinations and during backtracking.
- **Verification**: `test_max_attempts_budget_global` passes.
- **Status**: Resolved

### Issue 2: Explicit Input Word Validation & Normalization
- **Date**: 2027-01-01
- **Phase**: Crossword Engine Hardening
- **File**: `src/crossword_engine.py`
- **Function**: `normalize_word`
- **Root cause**: Input words were previously cleaned ad-hoc without uniform length, type, or character validation rules.
- **Solution**: Implemented `normalize_word()` enforcing uppercase English letters `[A-Z]` only, stripping whitespace, and enforcing bounds `min_word_len <= len(word) <= size`.
- **Verification**: `test_word_normalization_and_validation` passes.
- **Status**: Resolved

### Issue 3: `can_place()` validation for unsupported directions and coordinates
- **Date**: 2027-01-01
- **Phase**: Crossword Engine Hardening
- **File**: `src/crossword_engine.py`
- **Function**: `can_place`
- **Root cause**: Invalid directions (e.g. `"diagonal"`) or negative/out-of-bounds start coordinates were not explicitly rejected at the top of `can_place()`.
- **Solution**: Added explicit checks for direction in `("across", "down")`, coordinate bounds (`0 <= r < size`, `0 <= c < size`), and word length bounds.
- **Verification**: `test_can_place_invalid_direction_and_coordinates` passes.
- **Status**: Resolved

### Issue 4: Strengthened Final Grid Validation (`validate_grid()`)
- **Date**: 2027-01-01
- **Phase**: Crossword Engine Hardening
- **File**: `src/crossword_engine.py`
- **Function**: `validate_grid`
- **Root cause**: Final puzzle grids were only partially checked after solving.
- **Solution**: Implemented comprehensive `validate_grid()` method verifying: exact word count (`word_count`), distinct words, exact grid-to-entry character matching, intersection validity, connectivity, and absence of unintended word runs or stray fragments.
- **Verification**: `test_tampered_grid_detected` and `test_eight_words_integration_placement` pass.
- **Status**: Resolved

### Issue 5: Grid Dimensions, Stray Letters & Placement Robustness
- **Date**: 2027-01-01
- **Phase**: Crossword Engine Hardening & Final Correctness Review
- **File**: `src/crossword_engine.py`, `tests/test_crossword_engine.py`
- **Function**: `validate_grid`, `place`, `has_stray_letters`
- **Root cause**: Direct calls to `place()` bypassed coordinate/direction validity checks, and grid dimension/isolated stray letter checks were missing.
- **Solution**: Enforced exact `size x size` dimensions in `validate_grid()`, added `has_stray_letters()` to detect orphan letters not belonging to any placed entry, and added pre-placement validation in `place()` to prevent grid corruption. Added regression tests (`test_grid_dimensions_enforcement`, `test_stray_letters_detection`, `test_place_robustness_prevents_corruption`).
- **Verification**: All 12 unit and regression tests pass successfully.
- **Status**: Resolved


---

## [2027-01-01] Phase A: Database Configuration & Neon Connectivity

### Issue 1: Silent SQLite fallback
- **Date**: 2027-01-01
- **Phase**: Phase A — Database Configuration
- **File**: `src/db/config.py`
- **Function**: `_resolve_database_url()`
- **Root cause**: Original code silently fell back to SQLite when `DATABASE_URL` was missing, masking misconfiguration.
- **Solution**: Removed silent fallback; `_resolve_database_url()` now raises `ConfigurationError` unless `DATABASE_URL` is set (or explicit SQLite opt-in via `ENVIRONMENT=test` + `SQLITE_TEST_DB`).
- **Verification**: `test_missing_database_url_raises_configuration_error` passes.
- **Status**: Resolved

### Issue 2: Module-level engine/session creation failing on import
- **Date**: 2027-01-01
- **Phase**: Phase A — Database Configuration
- **File**: `src/db/config.py`
- **Root cause**: `SessionLocal = sessionmaker(..., bind=get_engine())` executed at import time, triggering `_resolve_database_url()` and raising `ConfigurationError` before tests could assert it.
- **Solution**: Introduced lazy `_LazySessionFactory` proxy deferring engine resolution until first use; `reset_config()` resets factory cache. Engine already wrapped in `_LazyEngine` proxy.
- **Verification**: `test_missing_database_url_raises_configuration_error`, `test_sqlite_only_allowed_in_test_environment` pass; full suite 18 passed, 1 skipped.
- **Status**: Resolved

### Issue 3: Credential-safe logging
- **Date**: 2027-01-01
- **Phase**: Phase A — Database Configuration
- **File**: `src/db/config.py`
- **Function**: `_mask_credentials()`, `check_connection()`
- **Root cause**: Risk of leaking database URL/password in logs.
- **Solution**: Added `_mask_credentials()` using SQLAlchemy URL parser; session errors log generic messages without URLs.
- **Verification**: Code review; no credentials logged.
- **Status**: Resolved

## [2027-01-01] Phase A Final Corrections

### Issue 1: Session tests now use actual get_session()
- **Date**: 2027-01-01
- **Phase**: Phase A — Final Corrections
- **File**: `tests/test_db_connectivity.py`
- **Root cause**: Original session tests used a manually created SessionLocal, not the actual `get_session()` context manager from config.py.
- **Solution**: Rewrote `test_session_commit_and_rollback` to monkeypatch the engine and use `config.get_session()`, verifying commit, rollback, and session closure.
- **Verification**: Test passes.
- **Status**: Resolved

### Issue 2: Engine disposal in reset_config()
- **Date**: 2027-01-01
- **Phase**: Phase A — Final Corrections
- **File**: `src/db/config.py`
- **Function**: `reset_config()`
- **Root cause**: `reset_config()` cleared cached references without disposing the SQLAlchemy engine, leaking connections.
- **Solution**: Added `_engine.dispose()` call before clearing references.
- **Verification**: Code review; no connection leaks.
- **Status**: Resolved

### Issue 3: Pooling configuration validation
- **Date**: 2027-01-01
- **Phase**: Phase A — Final Corrections
- **File**: `src/db/config.py`
- **Function**: `_build_engine()`
- **Root cause**: Pool values (pool_size, max_overflow, pool_timeout, pool_recycle) were not validated; negative or unreasonable values could be passed silently.
- **Solution**: Added validation rejecting negative/out-of-range values with clear `ConfigurationError` messages.
- **Verification**: Code review; invalid configs now raise.
- **Status**: Resolved

### Issue 4: Credential-safe error logging
- **Date**: 2027-01-01
- **Phase**: Phase A — Final Corrections
- **File**: `src/db/config.py`
- **Root cause**: Risk of leaking connection URLs/credentials in error logs.
- **Solution**: Session and connection errors log generic messages; `_mask_credentials()` available for safe URL rendering. No URL/password logged.
- **Verification**: Code review.
- **Status**: Resolved

## [2027-01-01] Phase B: SQLAlchemy Models and Relationships

### Implemented models in src/db/models.py
- ExperimentRun, NewsSnapshot, Article, PuzzleRun, CleanupLog
- PostgreSQL UUID and JSONB types
- Relationships, foreign keys, check constraints, unique constraints, indexes
- Cascade: articles cascade delete with snapshot; experiments use SET NULL on snapshot/puzzle_run

### Testing note
- Models require PostgreSQL (Neon) for integration tests; SQLite cannot render UUID/JSONB.
- Use RUN_REAL_DB_TESTS=1 with a dedicated Neon test branch.

### Status
- Phase B models complete. Awaiting review.

## [2027-01-01] Phase B Corrections

### ExperimentRun cascade fix
- **Root cause**: cascade="all, delete-orphan" conflicted with FK ON DELETE SET NULL.
- **Solution**: Changed to cascade="save-update, merge" with passive_deletes=True. Deleting an experiment preserves snapshots/puzzle runs and nulls experiment_id.

### Player results storage
- Kept in JSONB (evaluation_results). Exactly three persona results required before marking puzzle completed. Documented in DATABASE_DESIGN.md.

### Integration test safety
- TEST_DATABASE_URL required; no fallback to DATABASE_URL even with RUN_REAL_DB_TESTS=1.
- Production DB guard: database name containing "prod" is skipped; ALLOW_PRODUCTION_DB=1 hard-fails.

### Status
- Phase B corrections complete. Tests: 23 passed, 14 skipped.

## [2027-01-01] Phase C: Alembic Migrations

### Setup
- `alembic init alembic`
- env.py configured to use `src.db.config.get_database_url()` and `Base.metadata`.
- Models imported to register tables.
- No hardcoded credentials; no duplicate configuration.

### Initial migration
- Created `alembic/versions/0001_initial_schema.py` manually (offline generation not possible without a live DB).
- Includes all 5 tables, UUID PKs, JSONB, FKs with ON DELETE rules, unique/check constraints, indexes, timestamps.
- Downgrade drops tables in reverse dependency order.

### Status
- Phase C migration files complete. Live upgrade/downgrade tests require a dedicated PostgreSQL test database.

## [2027-01-01] Phase D Review Correction: expire_on_commit=False
- **Phase**: Phase D — Persistence Services (review correction)
- **File**: `src/db/config.py`
- **Function**: `_safe_session_factory()`
- **Root cause**: Persistence services return SQLAlchemy ORM objects after `get_session()` closes the session. With SQLAlchemy's default `expire_on_commit=True`, accessing returned object attributes raised `DetachedInstanceError`.
- **Solution**: Configured the session factory used by `get_session()` with `expire_on_commit=False`. No services or repositories rewritten.
- **Regression tests**: Added tests in `tests/test_db_services.py` verifying returned objects from ExperimentService, SnapshotService, ArticleService, and PuzzleService remain readable after the session closes (plus CleanupService and factory-level checks).
- **Verification**: 33 passed in `tests/test_db_services.py` against a dedicated ephemeral PostgreSQL test database with migrated schema.
- **Status**: Resolved. Phase E not started.

## [2027-01-01] Phase D Correction: ArticleService IntegrityError handling
- **Phase**: Phase D — Persistence Services (correction)
- **File**: `src/db/services/article_service.py`
- **Function**: `insert_article_or_duplicate()`
- **Root cause**: After an IntegrityError from a duplicate canonical_url race, the original code re-queried within the same (now aborted) transaction, which fails under SQLAlchemy; no savepoint was used.
- **Solution**: Wrapped the insert in `session.begin_nested()` (savepoint) so an IntegrityError rolls back only the nested transaction, leaving the outer transaction usable; re-query the existing article safely; return it without overwriting; re-raise if no matching article exists.
- **Regression tests**: Added `test_article_insert_or_duplicate_race_does_not_abort_transaction` and `test_article_insert_or_duplicate_re_raises_when_no_matching_article` in `tests/test_db_services.py`.
- **Verification**: 34 passed in `tests/test_db_services.py` against a dedicated ephemeral PostgreSQL test database with migrated schema.
- **Status**: Resolved. Phase E not started.

## [2027-01-01] Phase E: Snapshot Immutability and Isolation
- **Phase**: Phase E — Snapshot Immutability and Isolation
- **Migration**: `alembic/versions/0002_snapshot_immutability.py` — three PostgreSQL triggers:
  - `trg_articles_immutable_on_completed` (BEFORE INSERT/UPDATE/DELETE on articles): blocks all article mutations when parent snapshot is completed.
  - `trg_news_snapshots_immutable_on_completed` (BEFORE UPDATE on news_snapshots): blocks status regression from completed and immutable field changes (puzzle_date, snapshot_type, experiment_id, round_number, ingestion_metadata, created_at). `expires_at` is deliberately excluded so retention extension remains permitted.
  - `trg_news_snapshots_no_delete_completed` (BEFORE DELETE on news_snapshots): blocks deletion of completed snapshots to preserve source data.
- **Application-level guards** (already present from Phase D): `SnapshotImmunityError` in article_service; `mark_completed`/`mark_failed` guards in snapshot_service; `_require_completed_snapshot` in puzzle_service.
- **Tests**: `tests/test_snapshot_immutability.py` (12 raw-SQL trigger tests) and Phase E tests in `tests/test_db_services.py` covering all completion criteria.
- **Verification**: 55 passed (43 in test_db_services.py + 12 in test_snapshot_immutability.py) against a dedicated ephemeral PostgreSQL test database with migrated schema.
- **Status**: Resolved. Phase F not started.

## [2027-01-01] Phase E Review Correction: snapshot deletion policy + article move protection
- **Phase**: Phase E — Snapshot Immutability and Isolation (review correction)
- **Migration**: `alembic/versions/0002_snapshot_immutability.py`
- **Changes**:
  - Replaced blanket completed-snapshot deletion block with `restrict_snapshot_deletion()` trigger gated on `app.cleanup_authorized` GUC. Only expired development snapshots deletable by authorized cleanup; training/evaluation snapshots and puzzle-run-referenced snapshots rejected.
  - Updated article trigger to also protect `OLD.snapshot_id`: an article cannot be moved into or out of a completed snapshot.
- **Tests**: Added authorized-deletion, training/evaluation rejection, unauthorized rejection, not-expired rejection, puzzle-run protection, and article-move rejection tests.
- **Verification**: 61 passed against dedicated ephemeral PostgreSQL test database.
- **Status**: Resolved. Phase F not started.

## [2027-01-03] Phase F/G/H Consolidation
- Removed stray "PY"/"echo done" lines from src/cleanup.py; verified compile.
- Added minimal GitHub Actions scheduled cleanup workflow (.github/workflows/cleanup.yml) defaulting to dry-run; destructive execution disabled until verified.
- Limitations: cleanup authorization relies on SECURITY DEFINER function; role-based grants require manual Neon role setup; concurrency safety relies on per-snapshot transactional revalidation; destructive tests not run against production Neon.

## [2027-01-03] Phase 4 Corrections & Phase 5 AI Creator Implementation
- **LiteLLM Structured Parsing**: Updated `AICreator` to parse LLM structured outputs using `CandidateResponse.model_validate_json()`.
- **Configurable LLM Models**: Configured model selection from `LLM_MODEL` environment variable (defaulting to free-tier compatible models) rather than hardcoding.
- **Article Batching & Rate-Limit Optimization**: Grouped articles into batches of 4 per LLM call to fit within free-tier quotas.
- **Candidate Validation & Lineage**: Enforced 3-9 uppercase character constraints, verified evidence presence, checked for clue answer leakage, and preserved source `article_id` mappings.
- **Crossword Engine Grid Solving**: Connected valid candidates to `CrosswordEngine`, generating complete 9x9 puzzles and persisting runs in `puzzle_runs` via `puzzle_service.create_puzzle_run`.
- **Content Extraction & Retention Hardening**: Verified `trafilatura` extraction, tagged fallback descriptions as `[PARTIAL]` with `failed` extraction status, and aligned dev snapshot TTL to 24 hours (`DEV_SNAPSHOT_TTL_HOURS`).
- **Command-line Interface**: Implemented `src/cli.py` supporting both news ingestion (`ingest`) and crossword generation (`generate`).
