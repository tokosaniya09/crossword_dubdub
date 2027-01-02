"""Export puzzle runs to JSON format that passes check_puzzle.py validation.

Word ids/positions are derived from the grid itself (1-based row/col), matching
check_puzzle.py's own enumeration, so the exported file cannot drift from the
grid. Every word must resolve to a real article; a missing source is a hard
error rather than a placeholder.
"""
import json
import logging
from typing import Dict, List, Optional, Callable, Iterable
from datetime import date
from pathlib import Path

from sqlalchemy.orm.exc import DetachedInstanceError

from src.db.services import puzzle_service, article_service

logger = logging.getLogger(__name__)

VALID_TOPICS = {"sports", "entertainment", "current_affairs", "other"}
SIZE = 9
PERSONAS = ("sports_fan", "entertainment_fan", "current_affairs_fan")
LIMIT = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}


def normalize_grid(grid) -> List[str]:
    """Return the grid as SIZE strings of A-Z/#. Engine grids store spaces."""
    rows = []
    for row in grid:
        if isinstance(row, str):
            rows.append(row.replace(" ", "#"))
        else:
            rows.append("".join("#" if ch is None or str(ch) == " " else str(ch) for ch in row))
    if len(rows) != SIZE or any(len(r) != SIZE for r in rows):
        raise ValueError(f"Grid must be {SIZE}x{SIZE}, got {len(rows)} rows")
    if any(ch not in "A-Z#" for ch in "".join(rows)):
        # allow lower-case/unknown? be strict: only A-Z and #
        if not all(ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ#" for ch in "".join(rows)):
            raise ValueError("Grid contains characters other than A-Z/#")
    return rows


def grid_runs(grid_rows: List[str]) -> Dict[tuple, dict]:
    """Enumerate words exactly like check_puzzle.py, keyed by (dir, row0, col0)."""
    at = lambda r, c: grid_rows[r][c] if 0 <= r < SIZE and 0 <= c < SIZE else "#"
    runs = {}
    n = 0
    for r in range(SIZE):
        for c in range(SIZE):
            if at(r, c) == "#":
                continue
            starts = []
            for d, dr, dc in (("across", 0, 1), ("down", 1, 0)):
                if at(r - dr, c - dc) == "#" and at(r + dr, c + dc) != "#":
                    w, y, x = "", r, c
                    while at(y, x) != "#":
                        w += at(y, x)
                        y += dr
                        x += dc
                    starts.append((d, w))
            if starts:
                n += 1
                for d, w in starts:
                    runs[(d, r, c)] = {"direction": d, "row0": r, "col0": c, "answer": w, "number": n}
    return runs


def _find_entry(entries: Iterable[dict], direction: str, r0: int, c0: int) -> Optional[dict]:
    """Entries store 0-based positions; accept 1-based too."""
    for e in entries:
        if e.get("direction") != direction:
            continue
        r = e.get("start_row", e.get("row"))
        c = e.get("start_col", e.get("col"))
        if (isinstance(r, int) and isinstance(c, int) and
                ((r, c) == (r0, c0) or (r, c) == (r0 + 1, c0 + 1))):
            return e
    return None


def grid_word_ids(grid_rows: List[str]) -> Dict[str, str]:
    """Map answer -> check_puzzle id, using the exact enumeration in grid_runs."""
    rows = normalize_grid(grid_rows)
    ids = {}
    for idx, key in enumerate(sorted(grid_runs(rows).keys(), key=lambda k: (k[1], k[2], k[0])), start=1):
        info = grid_runs(rows)[key]
        ids[info["answer"]] = f"{info['number']}{info['direction'][0].upper()}"
    return ids


def build_puzzle(
    grid_data: dict,
    news_date: str,
    evaluation_results: Optional[dict] = None,
    persona_attempts: Optional[Dict[str, List[dict]]] = None,
    article_lookup: Optional[Callable[[str], object]] = None,
    solver_attempts: Optional[Dict[str, Dict[str, str]]] = None,
) -> dict:
    """Build the check_puzzle-compatible JSON payload.

    article_lookup(article_id) -> object with .title/.canonical_url/.publication_datetime/.topic
    solver_attempts: optional persona -> {word_id: guess} overriding evaluation_results.
    """
    grid_rows = normalize_grid(grid_data.get("grid", []))
    runs = grid_runs(grid_rows)
    entries = grid_data.get("entries", [])
    if not entries:
        raise ValueError("Grid must be 9x9 with at least one entry")

    if article_lookup is None:
        def article_lookup(article_id):
            try:
                return article_service.get_article(article_id)
            except Exception:
                return None

    ordered_keys = sorted(runs.keys(), key=lambda k: (k[1], k[2], k[0]))
    word_by_key = {}
    words_list = []
    for idx, key in enumerate(ordered_keys, start=1):
        info = runs[key]
        entry = _find_entry(entries, info["direction"], info["row0"], info["col0"])
        if entry is None:
            raise ValueError(f"Grid run {info['answer']} at {info['direction']}({info['row0']+1},{info['col0']+1}) has no entry")
        if entry["word"] != info["answer"]:
            raise ValueError(
                f"Entry word {entry['word']} does not match grid run {info['answer']} at {key}"
            )
        article_id = entry.get("article_id")
        if not article_id:
            raise ValueError(f"Missing article_id for word {info['answer']}")
        article = article_lookup(article_id)
        if article is None:
            raise ValueError(f"Source article not found for {article_id} (word {info['answer']})")
        url = getattr(article, "canonical_url", "") or ""
        if not url.startswith("http"):
            raise ValueError(f"Bad source url for article {article_id}: {url!r}")
        pub = getattr(article, "publication_datetime", None)
        if pub is None:
            raise ValueError(f"Article {article_id} has no publication date")
        pub_date = pub.date().isoformat()
        topic = entry.get("topic") or getattr(article, "topic", None) or "other"
        if topic not in VALID_TOPICS:
            topic = "other"

        wid = f"{info['number']}{info['direction'][0].upper()}"
        word_by_key[key] = wid
        words_list.append({
            "id": wid,
            "direction": info["direction"],
            "row": info["row0"] + 1,
            "col": info["col0"] + 1,
            "answer": info["answer"],
            "clue": entry["clue"],
            "topic": topic,
            "source": {
                "title": article.title,
                "url": url,
                "published_date": pub_date,
            },
        })

    evaluation_results = evaluation_results or {}
    solver_attempts = solver_attempts or {}

    plays = []
    for persona in PERSONAS:
        attempts: List[dict] = []
        if persona_attempts and persona in persona_attempts:
            for a in persona_attempts[persona]:
                attempts.append({"word": a["word"], "guess": a.get("guess", "")})
        elif persona in solver_attempts:
            attempts = [{"word": w, "guess": g} for w, g in solver_attempts[persona].items()]
        else:
            # The recorded attempts are the authoritative sequence: every entry is
            # played in grid order until the persona's miss limit is reached.
            solved_words = set(evaluation_results.get(persona, {}).get("solved_words", []))
            answer_by_word = {w["answer"]: w["id"] for w in words_list}
            solved_ids = {answer_by_word[s] for s in solved_words if s in answer_by_word}
            attempts = [{"word": w["id"], "guess": w["answer"] if w["id"] in solved_ids else ""} for w in words_list]

        word_by_id = {w["id"]: w for w in words_list}
        streak = 0
        for a in attempts:
            if streak >= LIMIT[persona]:
                break
            w = word_by_id.get(a["word"])
            if w is not None and a["guess"] == w["answer"]:
                streak = 0
            else:
                streak += 1
        gave_up = streak >= LIMIT[persona]

        played_ids = {a["word"] for a in attempts}
        solved_ids = {w["id"] for w in words_list
                      if w["answer"] in evaluation_results.get(persona, {}).get("solved_words", [])
                      and w["id"] in played_ids}
        plays.append({
            "persona": persona,
            "attempts": attempts,
            "gave_up": gave_up,
            "words_solved": len(solved_ids),
        })

    return {
        "puzzle_id": grid_data.get("puzzle_id", ""),
        "news_date": news_date,
        "grid": grid_rows,
        "words": words_list,
        "plays": plays,
    }


def export_puzzle_run(run_id, output_path: str, persona_attempts: Optional[Dict[str, List[dict]]] = None,
                      puzzle_id: Optional[str] = None) -> bool:
    # Load run + snapshot within a single session to avoid detached-instance errors.
    # Prefer the service (mockable in tests); load snapshot eagerly to avoid detached errors.
    run = puzzle_service.get_puzzle_run(run_id)
    if run is None:
        raise ValueError(f"Puzzle run {run_id} not found")
    if run.status != "completed":
        raise ValueError(f"Puzzle run {run_id} is not completed (status: {run.status})")
    if not run.grid_data:
        raise ValueError("No grid data in puzzle run")
    # A stored run is detached from its session, so reading run.snapshot fails.
    try:
        puzzle_date = run.snapshot.puzzle_date.isoformat()
    except DetachedInstanceError:
        from src.db.config import get_session
        from src.db.models import NewsSnapshot
        with get_session() as session:
            puzzle_date = session.get(NewsSnapshot, run.snapshot_id).puzzle_date.isoformat()
    grid_data = dict(run.grid_data)
    grid_data["puzzle_id"] = puzzle_id or run.puzzle_id
    eval_results = run.evaluation_results or {}

    puzzle = build_puzzle(
        grid_data,
        puzzle_date,
        eval_results,
        persona_attempts=persona_attempts,
    )

    from check_puzzle import check
    errors = check(puzzle)
    if errors:
        logger.error(f"Puzzle validation failed: {errors}")
        raise ValueError(f"Puzzle validation failed: {errors}")

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(puzzle, f, indent=2)
    logger.info(f"Exported puzzle to {output_path}")
    return True


def export_all_final_puzzles(experiment_id, output_dir: str) -> List[str]:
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