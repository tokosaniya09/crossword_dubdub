"""Lightweight autonomous learning helpers."""
import logging
from typing import Dict, List

logger = logging.getLogger(__name__)


def analyze_round(evaluation_results: Dict, grid_entries: List[dict]) -> Dict:
    """Analyze persona performance and clue difficulty from a completed round."""
    feedback = {"persona_solved": {}, "hard_clues": [], "easy_clues": []}
    for persona, res in evaluation_results.items():
        feedback["persona_solved"][persona] = res.get("solved_count", 0)
    for entry in grid_entries:
        word = entry["word"]
        # clue difficulty proxy: solved by fewer personas => harder
        solved_by = sum(1 for p, res in evaluation_results.items() if word in res.get("solved_words", []))
        if solved_by == 0:
            feedback["hard_clues"].append({"word": word, "clue": entry["clue"]})
        elif solved_by >= 2:
            feedback["easy_clues"].append({"word": word, "clue": entry["clue"]})
    return feedback


def update_strategy(prev_strategy: Dict, feedback: Dict) -> Dict:
    """Produce an updated creator strategy from feedback."""
    new_strategy = dict(prev_strategy or {})
    new_strategy["avoid_words"] = [c["word"] for c in feedback.get("hard_clues", [])]
    new_strategy["target_difficulty"] = "medium"
    new_strategy["reason"] = (
        f"Round had {len(feedback.get('hard_clues', []))} unsolved clues and "
        f"{len(feedback.get('easy_clues', []))} widely-solved clues."
    )
    return new_strategy


def strategy_prompt_suffix(strategy: Dict) -> str:
    if not strategy:
        return ""
    avoid = ", ".join(strategy.get("avoid_words", []))
    return (
        f"\n\nLEARNED STRATEGY (apply to candidate selection and clues):\n"
        f"- Avoid reusing these words: {avoid}\n"
        f"- Target difficulty: {strategy.get('target_difficulty', 'medium')}\n"
        f"- Reason: {strategy.get('reason', '')}\n"
    )
