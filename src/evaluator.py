"""
Deterministic Evaluator for Crossword Gameplay.

Evaluates persona performance, enforces miss limits, and computes target distance.
"""
from typing import List, Dict, Optional
import logging
from src.db.services import puzzle_service

logger = logging.getLogger(__name__)

class CrosswordEvaluator:
    def __init__(self, target_min: int = 5, target_max: int = 6):
        self.target_min = target_min
        self.target_max = target_max

    def compute_distance_penalty(self, solved_count: int) -> int:
        """
        Zero penalty when solved_count is within target range [5, 6].
        Increasing penalty as it moves outside.
        """
        if self.target_min <= solved_count <= self.target_max:
            return 0
        elif solved_count < self.target_min:
            return self.target_min - solved_count
        else:
            return solved_count - self.target_max

    def evaluate_gameplay(self, persona_name: str, solved_words: List[str], total_words: int = 8) -> Dict:
        count = len(solved_words)
        penalty = self.compute_distance_penalty(count)
        in_target_range = self.target_min <= count <= self.target_max

        return {
            "persona": persona_name,
            "solved_count": count,
            "total_words": total_words,
            "in_target_range": in_target_range,
            "distance_penalty": penalty,
            "solved_words": solved_words,
        }

    def evaluate_and_persist_run(self, run_id, persona_results: Dict[str, List[str]], total_words: int = 8) -> Dict:
        """
        Evaluate all 3 personas, record evaluation_results in puzzle_runs, and complete run.
        """
        eval_dict = {}
        for persona, solved_words in persona_results.items():
            eval_dict[persona] = self.evaluate_gameplay(persona, solved_words, total_words)

        # Save to database
        puzzle_service.save_evaluation_results(run_id, eval_dict)
        puzzle_service.complete_puzzle_run(run_id)
        logger.info(f"Successfully evaluated and persisted puzzle run {run_id}")
        return eval_dict
