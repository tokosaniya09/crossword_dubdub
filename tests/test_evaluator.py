import pytest
from src.evaluator import CrosswordEvaluator

def test_evaluator_target_range():
    ev = CrosswordEvaluator(target_min=5, target_max=6)
    # 5 solved -> penalty 0
    res5 = ev.evaluate_gameplay("sports", ["A", "B", "C", "D", "E"], 8)
    assert res5["distance_penalty"] == 0
    assert res5["in_target_range"] is True

    # 3 solved -> penalty 2
    res3 = ev.evaluate_gameplay("sports", ["A", "B", "C"], 8)
    assert res3["distance_penalty"] == 2
    assert res3["in_target_range"] is False

    # 8 solved -> penalty 2
    res8 = ev.evaluate_gameplay("sports", ["A", "B", "C", "D", "E", "F", "G", "H"], 8)
    assert res8["distance_penalty"] == 2
    assert res8["in_target_range"] is False
