import pytest
from src.crossword_engine import CrosswordEngine

def test_crossword_valid_placement_and_solving():
    engine = CrosswordEngine(size=9, word_count=3, min_word_len=3)
    # Words with clear intersection letters
    words = ["CAT", "ACT", "TAB"]
    assert engine.solve(words) is True
    assert len(engine.placed) == 3
    assert engine.is_connected() is True
    assert engine.all_intersections_valid() is True
    assert engine.has_unintended_words() is False

def test_max_attempts_budget():
    engine = CrosswordEngine(size=9, word_count=8, min_word_len=3)
    words = ["ZZZ", "YYY", "XXX", "WWW", "VVV", "UUU", "TTT", "SSS"]
    # With a very low max_attempts, should terminate and return False
    res = engine.solve(words, max_attempts=5)
    assert res is False

def test_invalid_intersections_rejected():
    engine = CrosswordEngine(size=9, word_count=2, min_word_len=3)
    engine.place("CAT", 0, 0, "across")
    # Placing a word at (0,0) down with mismatching first letter 'D' vs 'C'
    assert engine.can_place("DOG", 0, 0, "down") is False

def test_disconnection_rejected():
    engine = CrosswordEngine(size=9, word_count=2, min_word_len=3)
    engine.grid = [[" " for _ in range(9)] for _ in range(9)]
    engine.place("CAT", 0, 0, "across")
    engine.place("DOG", 6, 6, "across")
    assert engine.is_connected() is False

def test_duplicate_words_handled():
    engine = CrosswordEngine(size=9, word_count=2, min_word_len=3)
    words = ["CAT", "CAT", "DOG"]
    # Should deduplicate "CAT" and successfully find 2 distinct words if possible
    res = engine.solve(words)
    if res:
        entries = engine.get_entries()
        assert len(entries) == 2
        unique_words = {e["word"] for e in entries}
        assert len(unique_words) == 2

def test_unintended_entries_detected():
    engine = CrosswordEngine(size=9, word_count=1, min_word_len=3)
    engine.place("CAT", 0, 0, "across")
    # Manually place an unapproved word run
    engine.grid[4][4] = "D"
    engine.grid[4][5] = "O"
    engine.grid[4][6] = "G"
    assert engine.has_unintended_words() is True
