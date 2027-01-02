# Progress Log — Crossword Dubdub

## Completed Phases
- **Phase A-E**: Database schema, SQLAlchemy 2.0 models, Alembic migrations, PostgreSQL persistence services, immutability triggers, and snapshot lifecycle management.
- **Phase F**: Automated cleanup service, dry-run mode, single-transaction atomic deletion, audit logging, and security authorization hardening.
- **Phase 4**: Real News Ingestion Pipeline
  - Integrated NewsAPI provider with date filtering and topic mapping.
  - Implemented automatic topic classification (mapping business, politics, and technology to `current_affairs`).
  - Integrated existing PostgreSQL persistence services (`snapshot_service`, `article_service`) with transaction savepoints and idempotent deduplication (`insert_article_or_duplicate`).
  - Implemented pending-to-completed snapshot lifecycle validation.
  - Aligned development snapshot TTL retention to documented 24 hours policy (`DEV_SNAPSHOT_TTL_HOURS`).
  - Added full-content extraction status tracking and tagged fallback content with `[PARTIAL]` prefix.
- **Phase 5**: AI Creator & Puzzle Construction (`src/ai_creator.py`)
  - Integrated LiteLLM as unified multi-provider interface reading `LLM_MODEL` dynamically from environment.
  - Parsed structured JSON responses with `CandidateResponse.model_validate_json()`.
  - Implemented article batching to optimize free-tier API usage.
  - Enforced candidate constraints: uppercase A-Z, 3-9 letters, clue non-leakage, and evidence checking while preserving source `article_id`.
  - Wired candidate extraction into `CrosswordEngine` backtracking solver to construct and persist valid 9x9 grids into `puzzle_runs`.
  - Added runnable CLI (`src/cli.py`) for end-to-end ingestion and crossword puzzle generation.
