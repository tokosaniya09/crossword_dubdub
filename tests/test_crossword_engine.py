from src.crossword_engine import CrosswordEngine

def test_simple_placement():
    engine = CrosswordEngine(size=9, word_count=2, min_word_len=3)
    words = ["CAT", "DOG"]
    # This should find a valid placement or return False due to no intersection
    # But they share no letters, so maybe False. Let's test intersection.
    words2 = ["CAT", "ACT"]
    assert engine.solve(words2) is True
    assert len(engine.placed) == 2

def test_no_unintended_words():
    engine = CrosswordEngine(size=9, word_count=2, min_word_len=3)
    words = ["CAT", "ACT"]
    assert engine.solve(words) is True
    assert not engine.has_unintended_words()
