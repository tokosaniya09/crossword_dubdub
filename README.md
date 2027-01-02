# AI Crossword Engine

Self-Improving AI Crossword Engine — dubdub AI Engineer Internship Assignment.

## Quick Start

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your credentials (see Environment Variables below)
./venv/bin/alembic upgrade head
```

## Required Environment Variables

Create a `.env` file from `.env.example` and fill in all values:

| Variable | Description | Required | Example |
|----------|-------------|----------|---------|
| `DATABASE_URL` | PostgreSQL connection URI (Neon) | Yes | `postgresql+psycopg://user:pass@host/db?sslmode=require` |
| `ENVIRONMENT` | Mode: `development`, `staging`, `production`, `test` | Yes | `development` |
| `LLM_MODEL` | LiteLLM model identifier for free-tier model | Yes | `groq/openai/gpt-oss-20b` |
| `GROQ_API_KEY` | Groq API key for LLM_MODEL | Yes (if using Groq) | `gsk_...` |
| `GEMINI_API_KEY` | Google Gemini API key | No (if using Gemini) | `AIza...` or `AQ....` |
| `OPENAI_API_KEY` | OpenAI API key | No (if using OpenAI) | `sk-...` |
| `NEWS_API_KEY` | NewsAPI.org key for article ingestion | Yes | `...` |
| `DB_POOL_SIZE` | Connection pool size (default 5) | No | `5` |
| `DB_MAX_OVERFLOW` | Max overflow connections (default 10) | No | `10` |
| `DB_POOL_TIMEOUT` | Pool timeout seconds (default 30) | No | `30` |
| `DB_POOL_RECYCLE` | Pool recycle seconds (default 1800) | No | `1800` |
| `DEV_SNAPSHOT_TTL_HOURS` | Dev snapshot retention hours (default 24) | No | `24` |
| `CLEANUP_BATCH_SIZE` | Cleanup batch size (default 100) | No | `100` |

### Test Environment (optional)

For running tests against a dedicated test database:

| Variable | Description | Required |
|----------|-------------|----------|
| `TEST_DATABASE_URL` | Test PostgreSQL URL (must NOT be production) | Yes (for tests) |
| `ALLOW_PRODUCTION_DB` | Set to "1" to allow production DB (NEVER DO THIS) | No |

## Running the Pipeline

### 1. Ingest News (Development)

```bash
./venv/bin/python -m src.cli ingest --date 2026-12-30 --type development
```

### 2. Generate Single Crossword

```bash
./venv/bin/python -m src.cli generate --snapshot-id <SNAPSHOT_UUID> --model groq/openai/gpt-oss-20b
```

### 3. Run 5-Round Training Experiment

```bash
./venv/bin/python -m src.cli train --start-date 2026-12-25 --rounds 5 --model groq/openai/gpt-oss-20b
```

This runs:
- 5 consecutive days of news ingestion
- Crossword generation per day
- 3 personas solving independently (`sports_fan`, `entertainment_fan`, `current_affairs_fan`)
- Evaluation and persistence
- Autonomous learning: strategy updated per round, written to `improvement_log.json`

### 4. Generate 3 Final Puzzles

After training completes, use the experiment UUID:

```bash
./venv/bin/python -m src.cli final --experiment-id <EXPERIMENT_UUID> --output-dir final_puzzles
```

This exports JSON files that pass `check_puzzle.py` validation.

## Validate Puzzles

```bash
./venv/bin/python check_puzzle.py final_puzzles/*.json
```

Expected output: `PASS` for each file.

## Project Structure

```
src/
├── ai_creator.py          # Candidate extraction + puzzle construction
├── cli.py                 # Command-line interface
├── crossword_engine.py    # 9x9 backtracking grid builder
├── evaluator.py           # Scoring & persistence
├── export_puzzle.py       # JSON export for check_puzzle.py
├── learning.py            # Autonomous learning + improvement_log.json
├── news_ingestion.py      # NewsAPI + Trafilatura extraction
├── orchestrator.py        # 5-round training loop + final puzzles
├── player_personas.py     # 3 personas with info barriers
└── db/
    ├── config.py          # DB connection + pooling
    ├── models.py          # SQLAlchemy models
    ├── repositories/      # Query helpers (no transactions)
    └── services/          # Transaction-owning services

alembic/                   # Migrations (includes learning_state column)
check_puzzle.py            # Validator (stdlib only)
sample_puzzle.json         # Example passing puzzle
improvement_log.json       # Written during training (created at runtime)
docs/ERROR_LOG.md          # Error log (append-only, manual + automatic)
```

## Key Behaviors

- **Personas**: Three independent players with strict information barriers
  - `sports_fan`: full sports content, max 3 consecutive misses
  - `entertainment_fan`: full entertainment/celebrity/film/music, max 4 misses
  - `current_affairs_fan`: full politics/business/technology, max 6 misses
  - Other topics: headline only

- **Learning Loop**: After each round, `learning.py` analyzes:
  - Per-persona solved counts
  - Hard clues (solved by 0 personas) → added to `avoid_words`
  - Topic difficulty: `>6 solved` → harder, `<5 solved` → easier
  - Strategy passed to `AICreator` via prompt suffix
  - `improvement_log.json` appended each round

- **Export Format**: `check_puzzle.py` validates:
  - 9x9 grid (A-Z/#), exactly 8 words with unique IDs
  - Grid-position numbering (1A, 2D, etc.)
  - Real sources with http URLs matching `news_date`
  - All 3 personas with attempts, `gave_up`, `words_solved`
  - Connected grid, no clue contains answer

## Error Logging

All genuine errors are logged to `docs/ERROR_LOG.md` (append-only). Check this file when debugging.

## Development

```bash
# Run fast tests (no DB)
./venv/bin/python -m pytest tests/test_ai_creator.py tests/test_evaluator.py -q

# Run full test suite (requires TEST_DATABASE_URL)
./venv/bin/python -m pytest tests/ -q

# Lint
./venv/bin/ruff check src/
```