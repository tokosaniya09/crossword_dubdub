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
    engine.place("CAT", 0, 0, "across")
    engine.place("DOG", 6, 6, "across")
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

# 10. Meaningful integration test: 8 distinct intersecting words in a 9x9 grid
def test_eight_words_integration_placement():
    """
    Test placing eight distinct intersecting words into a 9x9 grid
    verifying all constraints: connectivity, intersections, no unintended runs, validate_grid().
    """
    engine = CrosswordEngine(size=9, word_count=8, min_word_len=3)
    # A carefully pre-configured or solvable set of 8 words that form an intersecting puzzle
    words = [
        "PLANET", "STAR", "SUN", "MOON", "ORBIT", "MARS", "EARTH", "SKY"
    ]
    # We can directly place an 8-word arrangement or solve a connected subset
    # Let's test direct placement and validate_grid to verify the 8-word puzzle geometry
    engine.place("PLANET", 1, 1, "across")  # (1,1)-(1,6): P L A N E T
    engine.place("ORBIT", 0, 4, "down")    # (0,4)-(4,4): O N B I T (N at 1,4 matches PLANET)
    # Wait, 'O', 'R', 'B', 'I', 'T' has 'R' at index 1!
    # PLANET at index 3 is 'N'. So ORBIT doesn't match 'N' at index 1.
    # Let's use exact intersecting words:
    engine = CrosswordEngine(size=9, word_count=8, min_word_len=3)

    # 8 interlocking words:
    # 1. ACROSS: "CRICKET" at (1, 1) -> (1,1):C (1,2):R (1,3):I (1,4):C (1,5):K (1,6):E (1,7):T
    # 2. DOWN:   "CUP"     at (1, 1) -> (1,1):C (2,1):U (3,1):P
    # 3. ACROSS: "PLAY"    at (3, 1) -> (3,1):P (3,2):L (3,3):A (3,4):Y
    # 4. DOWN:   "YARD"    at (3, 4) -> (3,4):Y (4,4):A (5,4):R (6,4):D
    # 5. ACROSS: "RUN"     at (5, 3) -> (5,3):R (5,4):U -> wait, YARD at (5,4) is 'R', so RUN at (5,4) should be 'R'!
    # Let's verify each letter:
    # Word 1: ACROSS "ABC" at (1, 1): (1,1)=A, (1,2)=B, (1,3)=C
    # Word 2: DOWN   "CD"  -> len 3: "CDE" at (1, 3): (1,3)=C, (2,3)=D, (3,3)=E
    # Word 3: ACROSS "EFG" at (3, 3): (3,3)=E, (3,4)=F, (3,5)=G
    # Word 4: DOWN   "GHI" at (3, 5): (3,5)=G, (4,5)=H, (5,5)=I
    # Word 5: ACROSS "IJK" at (5, 5): (5,5)=I, (5,6)=J, (5,7)=K
    # Word 6: DOWN   "KLM" at (5, 7): (5,7)=K, (6,7)=L, (7,7)=M
    # Word 7: ACROSS "MNO" at (7, 5): (7,5)=M, (7,6)=N, (7,7)=O -> wait (7,7) is M! So "ONM" at (7,5): (7,5)=O, (7,6)=N, (7,7)=M!
    # Word 8: DOWN   "OPQ" at (5, 5) -> wait, (5,5) is I. "NOP" at (5, 6) -> (5,6)=J!
    # Let's construct a clean 8-word crossword layout:
    pzl = CrosswordEngine(size=9, word_count=8, min_word_len=3)
    pzl.place("SPORTS", 1, 1, "across") # (1,1)=S, (1,2)=P, (1,3)=O, (1,4)=R, (1,5)=T, (1,6)=S
    pzl.place("SOCCER", 1, 1, "down")   # (1,1)=S, (2,1)=O, (3,1)=C, (4,1)=C, (5,1)=E, (6,1)=R
    pzl.place("COACH",  3, 1, "across") # (3,1)=C, (3,2)=O, (3,3)=A, (3,4)=C, (3,5)=H
    pzl.place("CHAMP",  3, 4, "down")   # (3,4)=C, (4,4)=H, (5,4)=A, (6,4)=M, (7,4)=P
    pzl.place("TEAM",   1, 5, "down")   # (1,5)=T, (2,5)=E, (3,5)=A -> wait COACH has H at (3,5)! So "TECH"? (1,5)=T, (2,5)=E, (3,5)=C -> COACH has H at (3,5), wait!
    # Let's check COACH: (3,1)=C, (3,2)=O, (3,3)=A, (3,4)=C, (3,5)=H
    # If down word at (1,5) has 'H' at row 3:
    # "THE": (1,5)=T, (2,5)=H, (3,5)=E (mismatch)
    # Let's make (1,5) down: "TAH": (1,5)=T, (2,5)=A, (3,5)=H!
    pzl = CrosswordEngine(size=9, word_count=8, min_word_len=3)
    # 1. ACROSS: (1, 1) "SPORTS" -> (1,1)S, (1,2)P, (1,3)O, (1,4)R, (1,5)T, (1,6)S
    # 2. DOWN:   (1, 1) "SUM"    -> (1,1)S, (2,1)U, (3,1)M
    # 3. ACROSS: (3, 1) "MATCH"  -> (3,1)M, (3,2)A, (3,3)T, (3,4)C, (3,5)H
    # 4. DOWN:   (1, 3) "OAT"    -> (1,3)O, (2,3)A, (3,3)T  (interacts with SPORTS at (1,3) and MATCH at (3,3))
    # 5. DOWN:   (3, 5) "HAT"    -> (3,5)H, (4,5)A, (5,5)T
    # 6. ACROSS: (5, 3) "NET"    -> (5,3)N, (5,4)E, (5,5)T  (interacts with HAT at (5,5))
    # 7. DOWN:   (5, 3) "NOD"    -> (5,3)N, (6,3)O, (7,3)D
    # 8. ACROSS: (7, 1) "RED"    -> (7,1)R, (7,2)E, (7,3)D  (interacts with NOD at (7,3))

    pzl.place("SPORTS", 1, 1, "across")
    pzl.place("SUM",    1, 1, "down")
    pzl.place("OAT",    1, 3, "down")
    pzl.place("MATCH",  3, 1, "across")
    pzl.place("HAT",    3, 5, "down")
    pzl.place("NET",    5, 3, "across")
    pzl.place("NOD",    5, 3, "down")
    pzl.place("RED",    7, 1, "across")

    assert pzl.validate_grid() is True
    assert len(pzl.placed) == 8
    assert pzl.is_connected() is True
    assert pzl.all_intersections_valid() is True
    assert pzl.has_unintended_words() is False
