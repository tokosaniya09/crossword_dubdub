"""
Unit tests for AI Creator candidate validation and parsing.
"""
import pytest
from src.ai_creator import AICreator, Candidate, _leaks_answer, CandidateResponse

def test_candidate_response_model_validate_json():
    raw_json = '{"candidates": [{"word": "ALPHA", "clue": "First letter of Greek alphabet", "evidence": "Alpha is first.", "article_id": "123e4567-e89b-12d3-a456-426614174000"}]}'
    parsed = CandidateResponse.model_validate_json(raw_json)
    assert len(parsed.candidates) == 1
    assert parsed.candidates[0].word == "ALPHA"
    assert parsed.candidates[0].clue == "First letter of Greek alphabet"
    assert parsed.candidates[0].article_id == "123e4567-e89b-12d3-a456-426614174000"

def test_clue_leakage_detection():
    assert _leaks_answer("The answer is APPLE here", "APPLE") is True
    assert _leaks_answer("A fruit that keeps doctor away", "APPLE") is False
    assert _leaks_answer("Look at a p p l e inside", "APPLE") is True

def test_candidate_validation_rules():
    creator = AICreator(model="gemini/gemini-1.5-flash")
    # Valid candidate
    VALID_ARTICLE_ID = "123e4567-e89b-12d3-a456-426614174000"
    c_valid = Candidate(word="PYTHON", clue="Popular programming language", evidence="Python was used.", article_id=VALID_ARTICLE_ID)
    res = creator._validate_candidate(c_valid, VALID_ARTICLE_ID)
    assert res is not None
    assert res["word"] == "PYTHON"
    assert res["article_id"] == VALID_ARTICLE_ID

    # Too short
    c_short = Candidate(word="AI", clue="Artificial Intelligence", evidence="AI is cool.", article_id=VALID_ARTICLE_ID)
    assert creator._validate_candidate(c_short, VALID_ARTICLE_ID) is None

    # Too long (>9 chars)
    c_long = Candidate(word="SUPERPYTHONIC", clue="Very pythonic", evidence="Superpythonic code.", article_id=VALID_ARTICLE_ID)
    assert creator._validate_candidate(c_long, VALID_ARTICLE_ID) is None

    # Non-alpha
    c_nonalpha = Candidate(word="PY-1", clue="Version 1", evidence="Py-1 is old.", article_id=VALID_ARTICLE_ID)
    assert creator._validate_candidate(c_nonalpha, VALID_ARTICLE_ID) is None

    # Leaking clue
    c_leak = Candidate(word="PYTHON", clue="A python script", evidence="Python is cool.", article_id=VALID_ARTICLE_ID)
    assert creator._validate_candidate(c_leak, VALID_ARTICLE_ID) is None

    # Invalid article_id must be rejected, never assigned arbitrarily
    c_bad_article = Candidate(word="PYTHON", clue="Programming language", evidence="Python was used.", article_id="not-a-uuid")
    assert creator._validate_candidate(c_bad_article, VALID_ARTICLE_ID) is None
