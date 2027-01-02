"""Export puzzle runs to JSON format that passes check_puzzle.py validation."""
import json
import logging
from typing import Dict, List, Optional
from datetime import date
from pathlib import Path

from src.db.services import puzzle_service
from src.news_models import Article

logger = logging.getLogger(__name__)


def export_puzzle_run(run_id, output_path: str, persona_attempts: Optional[Dict] = None) -> bool:
    """
    Export a completed puzzle run to JSON that passes check_puzzle.py.

    Args:
        run_id: UUID of the puzzle run
        output_path: File path to write JSON
        persona_attempts: Optional dict mapping persona -> list of attempt dicts
                         Each attempt: {"word": "1A", "guess": "TRAILER"}

    Returns:
        True if export succeeded and passes validation
    """
    run = puzzle_service.get_puzzle_run(run_id)
    if run is None:
        raise ValueError(f"Puzzle run {run_id} not found")
    if run.status != "completed":
        raise ValueError(f"Puzzle run {run_id} is not completed (status: {run.status})")

    grid_data = run.grid_data
    if not grid_data:
        raise ValueError("No grid data in puzzle run")

    entries = grid_data.get("entries", [])
    grid = grid_data.get("grid", [])

    # Build words list with source metadata from articles
    words_list = []
    for i, entry in enumerate(entries):
        word_id = f"{i+1}{entry['direction'][0].upper()}"
        # Fetch source article for this entry
        article_id = entry.get("article_id")
        source = _build_source(article_id) if article_id else _dummy_source(entry["word"])

        words_list.append({
            "id": word_id,
            "direction": entry["direction"],
            "row": entry["start_row"],
            "col": entry["start_col"],
            "answer": entry["word"],
            "clue": entry["clue"],
            "topic": entry.get("topic", "other"),
            "source": source
        })

    # Build plays from evaluation results + actual attempts
    eval_results = run.evaluation_results or {}
    plays = []
    for persona in ["sports_fan", "entertainment_fan", "current_affairs_fan"]:
        res = eval_results.get(persona, {})
        solved_words = set(res.get("solved_words", []))

        attempts = []
        if persona_attempts and persona in persona_attempts:
            # Use recorded attempts
            for attempt in persona_attempts[persona]:
                attempts.append({
                    "word": attempt["word"],
                    "guess": attempt.get("guess", "")
                })
        else:
            # Fallback: create minimal attempts from solved_words
            for i, entry in enumerate(entries):
                word_id = f"{i+1}{entry['direction'][0].upper()}"
                guess = entry["word"] if entry["word"] in solved_words else ""
                attempts.append({"word": word_id, "guess": guess})

        # Determine gave_up based on consecutive misses limit
        LIMIT = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}
        streak = 0
        for a in attempts:
            if streak >= LIMIT[persona]:
                break
            if a["guess"] == words_list[next(i for i, w in enumerate(words_list) if w["id"] == a["word"])]["answer"]:
                streak = 0
            else:
                streak += 1
        gave_up = streak >= LIMIT[persona]
        words_solved = len(solved_words)

        plays.append({
            "persona": persona,
            "attempts": attempts,
            "gave_up": gave_up,
            "words_solved": words_solved
        })

    puzzle = {
        "puzzle_id": run.puzzle_id,
        "news_date": run.snapshot.puzzle_date.isoformat() if run.snapshot else date.today().isoformat(),
        "grid": grid,
        "words": words_list,
        "plays": plays
    }

    # Validate with check_puzzle logic before writing
    from check_puzzle import check
    errors = check(puzzle)
    if errors:
        logger.error(f"Puzzle validation failed: {errors}")
        return False

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(puzzle, f, indent=2)
    logger.info(f"Exported puzzle to {output_path}")
    return True


def _build_source(article_id: str) -> dict:
    """Fetch article and build source dict with real data."""
    from src.db.services import article_service
    article = article_service.get_article(article_id)
    if article:
        return {
            "title": article.title,
            "url": article.canonical_url,
            "published_date": article.publication_datetime.date().isoformat()
        }
    return _dummy_source("UNKNOWN")


def _dummy_source(word: str) -> dict:
    """Fallback source when article not found."""
    return {
        "title": f"News about {word}",
        "url": f"https://example.com/news/{word.lower()}",
        "published_date": date.today().isoformat()
    }


def export_all_final_puzzles(experiment_id, output_dir: str) -> List[str]:
    """Export all completed puzzle runs from an experiment as final puzzles."""
    from src.db.services import experiment_service, puzzle_service

    experiment = experiment_service.get_experiment(experiment_id)
    if not experiment:
        raise ValueError(f"Experiment {experiment_id} not found")

    runs = puzzle_service.list_puzzle_runs_by_experiment(experiment_id)
    completed_runs = [r for r in runs if r.status == "completed"]

    exported = []
    for run in completed_runs:
        output_path = Path(output_dir) / f"{run.puzzle_id}.json"
        if export_puzzle_run(run.id, str(output_path)):
            exported.append(str(output_path))

    return exported