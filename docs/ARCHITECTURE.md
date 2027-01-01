# Architecture & System Design

## Overview
- **Language**: Python 3.10+
- **Database & Persistence**: Neon PostgreSQL, SQLAlchemy 2.0 ORM, Alembic migrations, Connection pooling via `psycopg[binary]`.
- **Data Retention & Cron**: Automated TTL-based cleanup with audit logging, scheduled via GitHub Actions workflow (`workflow_dispatch` and daily cron).
- **Components**:
  1. **News Ingestion & Database Persistence**: Fetches, normalizes, deduplicates, and persists news articles into isolated snapshots linked to experiments and puzzle runs.
  2. **Candidate Extraction & Crossword Engine**: Deterministic constraint satisfaction solver / backtracking algorithm to generate 9x9 connected crosswords with 8 words from valid news candidate answers.
  3. **Clue Generator & Validator**: LLM-based grounded clue generation with semantic and factual validation.
  4. **Player Simulation Engine**: Three personas with strict information barriers and persona-specific reading rules sharing the same puzzle execution snapshot.
  5. **Deterministic Evaluator**: Scores performance, enforces miss limits, and computes target distance.
  6. **Autonomous Learning Mechanism**: Adjusts creator strategy across 5 training rounds based on gameplay feedback.
  7. **Orchestrator**: Manages end-to-end training and final evaluation.
