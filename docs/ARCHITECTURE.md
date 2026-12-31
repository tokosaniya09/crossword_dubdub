# Architecture & System Design

## Overview
- **Language**: Python 3.10+
- **Components**:
  1. **News Ingestion Pipeline**: Fetches, normalizes, deduplicates, and classifies real news articles for a given date.
  2. **Candidate Extraction & Crossword Engine**: Deterministic constraint satisfaction solver / backtracking algorithm to generate 9x9 connected crosswords with 8 words from valid news candidate answers.
  3. **Clue Generator & Validator**: LLM-based grounded clue generation with semantic and factual validation.
  4. **Player Simulation Engine**: Three personas with strict information barriers and persona-specific reading rules.
  5. **Deterministic Evaluator**: Scores performance, enforces miss limits, and computes target distance.
  6. **Autonomous Learning Mechanism**: Adjusts creator strategy across 5 training rounds based on gameplay feedback.
  7. **Orchestrator**: Manages end-to-end training and final evaluation.
