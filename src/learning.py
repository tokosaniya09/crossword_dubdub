"""Lightweight autonomous learning helpers."""
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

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


LEVEL_NAMES = {-2: "much easier", -1: "easier", 0: "medium",
               1: "harder", 2: "much harder", 3: "hardest"}

CLUE_STYLE = {
    "much easier": "quote the article's context closely, naming the people or event involved",
    "easier": "give two clear facts from the article that point to the answer",
    "medium": "give one clear fact, rephrased in your own words",
    "harder": "do not reuse phrases from the headline or article; use a synonym-style definition",
    "much harder": "give an indirect definition from one minor detail; no names from the headline",
    "hardest": "use a short, oblique but fair definition; pick words found in the article body, not the headline",
}


def update_strategy(prev_strategy: Dict, feedback: Dict, persona_solved_counts: Optional[Dict] = None) -> Dict:
    """Produce an updated creator strategy from feedback.

    Adjusts target difficulty per persona topic:
    - If persona solved > 6 words: make clues harder for that topic
    - If persona solved < 5 words: make clues easier for that topic
    """
    new_strategy = dict(prev_strategy or {})
    new_strategy["avoid_words"] = [c["word"] for c in feedback.get("hard_clues", [])]

    # Per-topic difficulty adjustments based on persona performance
    topic_difficulty = dict(new_strategy.get("topic_difficulty", {}))
    levels = dict(new_strategy.get("levels", {}))
    topic_map = {
        "sports_fan": "sports",
        "entertainment_fan": "entertainment",
        "current_affairs_fan": "current_affairs",
    }

    if persona_solved_counts:
        for persona, count in persona_solved_counts.items():
            topic = topic_map.get(persona)
            if not topic:
                continue
            # Step the level up or down so repeated easy rounds keep getting harder.
            level = levels.get(topic, 0)
            if count > 6:
                level = min(level + 1, 3)
            elif count < 5:
                level = max(level - 1, -2)
            levels[topic] = level
            topic_difficulty[topic] = LEVEL_NAMES[level]

    new_strategy["topic_difficulty"] = topic_difficulty
    new_strategy["levels"] = levels
    new_strategy["target_difficulty"] = "medium"  # overall default
    new_strategy["reason"] = (
        f"Round had {len(feedback.get('hard_clues', []))} unsolved clues and "
        f"{len(feedback.get('easy_clues', []))} widely-solved clues. "
        f"Topic adjustments: {topic_difficulty}"
    )
    return new_strategy


def strategy_prompt_suffix(strategy: Dict) -> str:
    if not strategy:
        return ""
    avoid = ", ".join(strategy.get("avoid_words", []))
    topic_diff = strategy.get("topic_difficulty", {})
    topic_lines = [f"- {topic}: {diff}. Clues for this topic: {CLUE_STYLE.get(diff, '')}"
                   for topic, diff in topic_diff.items()]
    topic_str = "\n".join(topic_lines) if topic_lines else "- (none)"
    return (
        f"\n\nLEARNED STRATEGY (apply to candidate selection and clues):\n"
        f"- Avoid reusing these words: {avoid}\n"
        f"- Target difficulty per topic:\n{topic_str}\n"
        f"- Reason: {strategy.get('reason', '')}\n"
    )


def log_improvement(round_num: int, feedback: Dict, strategy: Dict,
                    persona_solved_counts: Dict, penalties: Dict,
                    log_path: str = "improvement_log.json") -> None:
    """Write improvement_log.json after each round."""
    entry = {
        "round": round_num,
        "feedback": feedback,
        "strategy_applied": strategy,
        "persona_solved_counts": persona_solved_counts,
        "penalties": penalties,
        "topic_difficulty": strategy.get("topic_difficulty", {}),
    }
    path = Path(log_path)
    if path.exists():
        try:
            with open(path, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            data = []
    else:
        data = []
    data.append(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    logger.info(f"Wrote improvement log to {log_path}")
