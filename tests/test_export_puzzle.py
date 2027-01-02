"""Tests for puzzle export: no dummy sources, real 1-based positions/topics, check_puzzle-compatible.

Run with: pytest tests/test_export_puzzle.py (no database required).
"""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.export_puzzle import build_puzzle, export_puzzle_run  # noqa: E402

FIXTURE = json.loads((ROOT / "sample_puzzle.json").read_text())


class FakeArticle:
    def __init__(self, word, topic):
        self.title = f"Real article about {word}"
        self.canonical_url = f"https://example.com/news/{word.lower()}"
        self.publication_datetime = datetime(2026, 12, 30, 12, 0, 0)
        self.topic = topic


def make_grid_data():
    entries = []
    for w in FIXTURE["words"]:
        entries.append({
            "word": w["answer"],
            "start_row": w["row"] - 1,   # engine stores 0-based
            "start_col": w["col"] - 1,
            "direction": w["direction"],
            "clue": w["clue"],
            "article_id": f"art-{w['id']}",
            "topic": w["topic"],
        })
    return {"grid": FIXTURE["grid"], "entries": entries, "puzzle_id": FIXTURE["puzzle_id"]}


def make_lookup(missing=(), no_pub=(), bad_url=()):
    def lookup(article_id):
        if article_id in missing:
            return None
        a = FakeArticle("x", "other")
        a.title = f"Real article about {article_id}"
        a.canonical_url = f"https://example.com/news/{article_id}"
        a.publication_datetime = (None if article_id in no_pub else datetime(2026, 12, 30, 9, 0, 0))
        if article_id in bad_url:
            a.canonical_url = "not-a-url"
        return a
    return lookup


def all_solved_results():
    return {
        p: {"solved_words": [w["answer"] for w in FIXTURE["words"]], "solved_count": 8}
        for p in ("sports_fan", "entertainment_fan", "current_affairs_fan")
    }


def test_build_puzzle_positions_and_ids_are_1_based_and_match_checker():
    puzzle = build_puzzle(
        make_grid_data(),
        FIXTURE["news_date"],
        evaluation_results=all_solved_results(),
        article_lookup=make_lookup(),
    )
    # check_puzzle ids: 1-based row/col derived from the grid
    from check_puzzle import check
    errors = check(puzzle)
    assert errors == []
    # ids are check_puzzle's 1-based enumeration counter, not row numbers


def test_topics_come_from_real_articles():
    puzzle = build_puzzle(
        make_grid_data(),
        FIXTURE["news_date"],
        evaluation_results=all_solved_results(),
        article_lookup=make_lookup(),
    )
    expected = {w["id"]: w["topic"] for w in FIXTURE["words"]}
    assert {w["id"]: w["topic"] for w in puzzle["words"]} == expected


def test_no_dummy_source_when_article_missing():
    # Missing article for the first word must raise, not emit an example.com placeholder.
    with pytest.raises(ValueError, match="Source article not found"):
        build_puzzle(
            make_grid_data(),
            FIXTURE["news_date"],
            evaluation_results=all_solved_results(),
            article_lookup=make_lookup(missing={"art-1D"}),
        )


def test_missing_article_id_raises():
    gd = make_grid_data()
    gd["entries"][0].pop("article_id")
    with pytest.raises(ValueError, match="Missing article_id"):
        build_puzzle(gd, FIXTURE["news_date"], article_lookup=make_lookup())


def test_bad_url_raises():
    with pytest.raises(ValueError, match="Bad source url"):
        build_puzzle(
            make_grid_data(),
            FIXTURE["news_date"],
            evaluation_results=all_solved_results(),
            article_lookup=make_lookup(bad_url={"art-1D"}),
        )


def test_empty_grid_raises():
    with pytest.raises(ValueError, match="9x9"):
        build_puzzle({"grid": [["A"] * 9] * 9, "entries": []},
                     FIXTURE["news_date"], article_lookup=make_lookup())


def test_too_many_attempts_beyond_limit_fails_validation():
    # sports_fan keeps guessing wrong after its 3rd miss -> violates the limit.
    results = all_solved_results()
    results["sports_fan"] = {"solved_words": [], "solved_count": 0}
    attempts = {"sports_fan": [{"word": w["id"], "guess": "ZZZZ"} for w in FIXTURE["words"]]}
    puzzle = build_puzzle(
        make_grid_data(), FIXTURE["news_date"], evaluation_results=results,
        persona_attempts=attempts, article_lookup=make_lookup(),
    )
    errors = [e for e in __import__("check_puzzle").check(puzzle) if "sports_fan" in e]
    assert errors, "expected play-limit violation to be reported"


def test_export_writes_passing_json_and_real_sources(tmp_path):
    # Simulate a completed run in memory by monkeypatching the repository lookup.
    from unittest.mock import patch

    class FakeRun:
        id = "00000000-0000-0000-0000-000000000001"
        puzzle_id = FIXTURE["puzzle_id"]
        status = "completed"
        grid_data = make_grid_data()
        evaluation_results = all_solved_results()

        class _Snap:
            puzzle_date = datetime(2026, 12, 30).date()

        snapshot = _Snap()

    path = tmp_path / "puzzle.json"
    # Provide a real article lookup by patching article_service.get_article.
    def fake_get(article_id):
        a = FakeArticle("x", "other")
        a.title = f"Real article about {article_id}"
        a.canonical_url = f"https://example.com/news/{article_id}"
        a.publication_datetime = __import__("datetime").datetime(2026, 12, 30, 9, 0, 0)
        a.topic = "other"
        return a
    with patch("src.export_puzzle.puzzle_service.get_puzzle_run", return_value=FakeRun()),          patch("src.db.services.article_service.get_article", side_effect=fake_get):
        assert export_puzzle_run(FakeRun.id, str(path)) is True

    out = json.loads(path.read_text())
    assert out["news_date"] == "2026-12-30"
    assert len(out["words"]) == 8
    # every source is real: http URL and the news date
    for w in out["words"]:
        assert w["source"]["url"].startswith("http")
        assert w["source"]["url"] != "https://example.com/news/" + w["answer"].lower()
        assert w["source"]["published_date"] == "2026-12-30"

    # Run the actual checker shipped in the repo.
    res = subprocess.run(
        [sys.executable, str(ROOT / "check_puzzle.py"), str(path)],
        capture_output=True, text=True,
    )
    assert res.returncode == 0, res.stdout + res.stderr


def test_export_incomplete_run_raises():
    from unittest.mock import patch

    class FakeRun:
        id = "00000000-0000-0000-0000-000000000002"
        status = "generated"

    with patch("src.export_puzzle.puzzle_service.get_puzzle_run", return_value=FakeRun()):
        with pytest.raises(ValueError, match="not completed"):
            export_puzzle_run(FakeRun.id, "/tmp/x.json")