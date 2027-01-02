"""
Unit tests for AI Creator candidate validation and parsing.
"""
import pytest
from src.ai_creator import AICreator, Candidate, _leaks_answer, CandidateResponse

def test_candidate_response_model_validate_json():
    raw_json = '{"candidates": [{"word": "ALPHA", "clue": "First letter of Greek alphabet", "evidence": "Alpha is first."}]}'
    parsed = CandidateResponse.model_validate_json(raw_json)
    assert len(parsed.candidates) == 1
    assert parsed.candidates[0].word == "ALPHA"
    assert parsed.candidates[0].clue == "First letter of Greek alphabet"

def test_clue_leakage_detection():
    assert _leaks_answer("The answer is APPLE here", "APPLE") is True
    assert _leaks_answer("A fruit that keeps doctor away", "APPLE") is False
    assert _leaks_answer("Look at a p p l e inside", "APPLE") is True

def test_candidate_validation_rules():
    creator = AICreator()
    # Valid candidate
    c_valid = Candidate(word="PYTHON", clue="Popular programming language", evidence="Python was used.")
    res = creator._validate_candidate(c_valid, "art-123")
    assert res is not None
    assert res["word"] == "PYTHON"
    assert res["article_id"] == "art-123"

    # Too short
    c_short = Candidate(word="AI", clue="Artificial Intelligence", evidence="AI is cool.")
    assert creator._validate_candidate(c_short, "art-123") is None

    # Too long (>9 chars)
    c_long = Candidate(word="SUPERPYTHONIC", clue="Very pythonic", evidence="Superpythonic code.")
    assert creator._validate_candidate(c_long, "art-123") is None

    # Non-alpha
    c_nonalpha = Candidate(word="PY-1", clue="Version 1", evidence="Py-1 is old.")
    assert creator._validate_candidate(c_nonalpha, "art-123") is None

    # Leaking clue
    c_leak = Candidate(word="PYTHON", clue="A python script", evidence="Python is cool.")
    assert creator._validate_candidate(c_leak, "art-123") is None
