# Error Log

This file is append-only. Every genuine error encountered during development
or execution is recorded here.

## 2026-01-02 - run_id UUID/string mismatch
- **Where**: `src/ai_creator.py` -> `src/db/services/puzzle_service.py`
- **Cause**: `construct_puzzle` returned `str(run.id)`, but `puzzle_service`
  expects a UUID. Caused `save_evaluation_results` to fail.
- **Fix**: Return `run.id` (UUID object) directly.

## 2026-01-02 - Full-text extraction used non-existent timeout kwarg
- **Where**: `src/news_ingestion.py` -> `extract_full_content`
- **Cause**: `trafilatura.fetch_url(url, timeout=...)` raised TypeError.
- **Fix**: Remove timeout argument; skip articles where extraction returns empty.

## 2026-01-02 - Persona name mismatch
- **Where**: `src/db/repositories/puzzle_repository.py` vs `src/player_personas.py`
- **Cause**: Repository expected `sports`/`entertainment`/`current_affairs` but
  personas used renamed keys. Mismatched evaluation validation.
- **Fix**: Align both to `sports_fan`/`entertainment_fan`/`current_affairs_fan`.

## 2026-01-02 - Gemini 404 and credential prefix validation
- **Where**: `src/ai_creator.py`, `src/player_personas.py`
- **Cause**: Hardcoded `gemini/gemini-1.5-flash` default; keys prefixed `AQ.`
  rejected by outdated validators.
- **Fix**: Require `LLM_MODEL` from `.env`; use Groq `groq/openai/gpt-oss-20b`
  with `GROQ_API_KEY`. No prefix validation.

## 2026-01-02 - End-to-end training run hung
- **Where**: `src/orchestrator.py` -> `run_training_experiment`
- **Cause**: Background script produced no output for 7+ min; likely network/LLM
  latency. No bounded timeout.
- **Status**: Open. Needs bounded timeouts + progress logs.
