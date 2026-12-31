# Requirements

## Functional Requirements
- **Creator Agent**: 
  - 9x9 grid, exactly eight words, connected crossword.
  - News-grounded (title, URL, pub date).
  - Uppercase A-Z only.
  - Length >= 3.
  - Valid intersections.
- **Player Agent**:
  - Three personas (Sports, Entertainment, Current Affairs).
  - Specific reading strategies (full article vs headline).
  - Defined miss limits (3, 4, 6 respectively).
  - No memory between puzzles.
- **Evaluation**:
  - Deterministic evaluator.
  - Target 5-6 words solved.
- **Self-Improvement**:
  - Autonomous 5-round training (different dates).
  - Record performance and auto-update creator state.
- **Final Evaluation**:
  - 3 unseen news dates.

## Non-Functional Requirements
- Modular, testable, reproducible.
- Strict info boundaries between agents.
- Deterministic crossword generation.
- No hardcoding or mocking of required logic.
- Observability and logging.

## Constraints
- 9x9 grid.
- Exactly 8 words.
- 5 training rounds.
- 3 final test puzzles.
- Python preferred.
- No credentials in repo.
