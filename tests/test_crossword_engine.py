import pytest
from src.crossword_engine import CrosswordEngine

# 1. Valid placement and solving
def test_crossword_valid_placement_and_solving():
    engine = CrosswordEngine(size=9, word_count=3, min_word_len=3)
    words = ["CAT", "ACT", "TAB"]
    assert engine.solve(words) is True
    assert len(engine.placed) == 3
    assert engine.is_connected() is True
    assert engine.all_intersections_valid() is True
    assert engine.has_unintended_words() is False
    assert engine.validate_grid() is True

# 2. Global search budget bounded across combinations
def test_max_attempts_budget_global():
    engine = CrosswordEngine(size=9, word_count=3, min_word_len=3)
    words = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"]
    res = engine.solve(words, max_attempts=15)
    assert res is False
    assert engine.attempts >= 15 # Verified budget reached and stopped

# 3. Input words validation and normalization
def test_word_normalization_and_validation():
    engine = CrosswordEngine(size=9, word_count=2, min_word_len=3)
    # Valid
    assert engine.normalize_word("cat") == "CAT"
    assert engine.normalize_word("  PYTHON ") == "PYTHON"
    # Invalid: non-alpha
    assert engine.normalize_word("CAT123") is None
    assert engine.normalize_word("AI-BOT") is None
    # Invalid: too short
    assert engine.normalize_word("HI") is None
    # Invalid: exceeds grid size (9)
    assert engine.normalize_word("LONGERTHANGRID") is None
    assert engine.normalize_word(12345) is None

# 4. can_place() coordinate and direction validation
def test_can_place_invalid_direction_and_coordinates():
    engine = CrosswordEngine(size=9, word_count=2, min_word_len=3)
    # Invalid direction
    assert engine.can_place("CAT", 0, 0, "diagonal") is False
    assert engine.can_place("CAT", 0, 0, "") is False
    # Negative coordinates
    assert engine.can_place("CAT", -1, 0, "across") is False
    assert engine.can_place("CAT", 0, -1, "down") is False
    # Out of grid coordinates
    assert engine.can_place("CAT", 9, 0, "across") is False
    assert engine.can_place("CAT", 0, 9, "down") is False
    # Word too long for remaining space
    assert engine.can_place("PYTHON", 0, 5, "across") is False

# 5. Invalid intersection rejection
def test_invalid_intersections_rejected():
    engine = CrosswordEngine(size=9, word_count=2, min_word_len=3)
    engine.place("CAT", 0, 0, "across")
    # First letter mismatch ('D' vs 'C' at (0,0))
    assert engine.can_place("DOG", 0, 0, "down") is False

# 6. Disconnection rejection
def test_disconnection_rejected():
    engine = CrosswordEngine(size=9, word_count=2, min_word_len=3)
    engine.grid = [[" " for _ in range(9)] for _ in range(9)]
    # Populate placed list directly to test component connectivity logic
    engine.placed = [(0, 0, "CAT", "across"), (6, 6, "DOG", "across")]
    engine.grid[0][0], engine.grid[0][1], engine.grid[0][2] = "C", "A", "T"
    engine.grid[6][6], engine.grid[6][7], engine.grid[6][8] = "D", "O", "G"
    assert engine.is_connected() is False
    assert engine.validate_grid() is False

# 7. Duplicate words handled
def test_duplicate_words_handled():
    engine = CrosswordEngine(size=9, word_count=2, min_word_len=3)
    words = ["CAT", "cat", "  CAT  ", "ACT"]
    assert engine.solve(words) is True
    entries = engine.get_entries()
    assert len(entries) == 2
    assert len({e["word"] for e in entries}) == 2

# 8. Unintended entries detected
def test_unintended_entries_detected():
    engine = CrosswordEngine(size=9, word_count=1, min_word_len=3)
    engine.place("CAT", 0, 0, "across")
    engine.grid[4][4] = "D"
    engine.grid[4][5] = "O"
    engine.grid[4][6] = "G"
    assert engine.has_unintended_words() is True
    assert engine.validate_grid() is False

# 9. Tampered grid detection in validate_grid()
def test_tampered_grid_detected():
    engine = CrosswordEngine(size=9, word_count=1, min_word_len=3)
    engine.place("CAT", 0, 0, "across")
    engine.grid[0][0] = "X" # altered character
    assert engine.validate_grid() is False

# Regression tests for safety
def test_grid_dimensions_enforcement():
    engine = CrosswordEngine(size=9)
    assert len(engine.grid) == 9
    assert all(len(row) == 9 for row in engine.grid)

def test_stray_letters_detection():
    engine = CrosswordEngine(size=9, word_count=1)
    engine.place("CAT", 0, 0, "across")
    engine.grid[5][5] = "Z"
    assert engine.has_stray_letters() is True
    assert engine.validate_grid() is False

def test_place_unplace_consistency():
    engine = CrosswordEngine(size=9)
    engine.place("CAT", 0, 0, "across")
    engine.place("TAB", 0, 2, "down") # Intersects at 'T'
    assert engine.grid[0][0] == "C"
    assert engine.grid[0][2] == "T"
    assert engine.grid[1][2] == "A"
    assert engine.grid[2][2] == "B"

    engine.unplace("TAB", 0, 2, "down")
    # 'T' should remain because CAT uses it
    assert engine.grid[0][2] == "T"
    assert engine.grid[1][2] == " "
    assert engine.grid[2][2] == " "

    engine.unplace("CAT", 0, 0, "across")
    # Grid should be empty now
    for r in range(9):
        for c in range(9):
            assert engine.grid[r][c] == " "
    assert len(engine.placed) == 0

def test_solve_three_words():
    engine = CrosswordEngine(size=9, word_count=3)
    words = ["TAD", "CAT", "DOG"]
    # These can intersect: CAT (across), TAD (down at index 2 'T'), DOG (across at index 2 'D' from TAD)
    # C A T
    #     A
    #     D O G
    assert engine.solve(words) is True
    assert engine.validate_grid() is True

def test_solve_large_pool():
    engine = CrosswordEngine(size=9, word_count=8)
    # 16 words, should be able to pick 8 that fit
    words = [
        "PYTHON", "RUST", "JAVA", "SWIFT", "KOTLIN", "GOLANG", "SCALA", "RUBY",
        "REACT", "VUE", "ANGULAR", "SVELTE", "NODE", "DENO", "BUN", "DOCKER"
    ]
    # This might take some attempts but should find a solution eventually
    assert engine.solve(words, max_attempts=50000) is True
    assert engine.validate_grid() is True

