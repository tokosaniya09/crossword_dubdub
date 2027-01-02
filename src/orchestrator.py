"""
Orchestrator for the 5-round training and improvement loop.
"""
import logging
from datetime import date, timedelta
from typing import List, Dict, Optional, Any

from .news_models import NewsSnapshot, Article
from .news_ingestion import NewsIngestor
from .crossword_engine import CrosswordEngine
from .ai_creator import AICreator
from .player_personas import PersonaPlayer
from .evaluator import CrosswordEvaluator
from .learning import analyze_round, update_strategy, strategy_prompt_suffix, log_improvement
from .db.services import experiment_service, puzzle_service, snapshot_service, article_service
from .export_puzzle import export_puzzle_run, export_all_final_puzzles, grid_word_ids

logger = logging.getLogger(__name__)


class TrainingOrchestrator:
    def __init__(self, start_date: date, rounds: int = 5, model: Optional[str] = None):
        self.start_date = start_date
        self.rounds = rounds
        self.model = model
        self.ingestor = NewsIngestor()
        self.evaluator = CrosswordEvaluator()
        self.creator = AICreator(model=model, strategy={})
        self.personas = {
            "sports_fan": PersonaPlayer("sports_fan", model=model),
            "entertainment_fan": PersonaPlayer("entertainment_fan", model=model),
            "current_affairs_fan": PersonaPlayer("current_affairs_fan", model=model),
        }
        self.learning_state: Dict = {}

    def run_training_experiment(self, search_tool_fn) -> List[dict]:
        logger.info(f"Starting {self.rounds}-round training experiment...")
        improvement_log = []
        experiment = experiment_service.create_experiment(
            experiment_name=f"crossword_training_{self.start_date.isoformat()}",
            status="running",
        )
        experiment_id = experiment.id
        logger.info(f"Experiment ID (needed for the final command): {experiment_id}")

        current_date = self.start_date
        for r in range(1, self.rounds + 1):
            logger.info(f"=== Training Round {r} (Date: {current_date}) ===")
            try:
                # 1. Ingest news for this date
                snapshot_id = self.ingestor.ingest_to_db(
                    current_date, snapshot_type="training", experiment_id=experiment_id, round_number=r
                )
                articles = article_service.list_articles(snapshot_id)
                context_articles = list(articles)

                # 2. Generate crossword
                result = self.creator.construct_puzzle(snapshot_id)
                if result is None:
                    raise RuntimeError("Failed to construct puzzle")
                run_id = result["run_id"]
                grid_data = dict(result["grid_data"])
                entries = grid_data["entries"]

                # 3. Run all three personas independently - record ALL attempts
                persona_results: Dict[str, List[str]] = {p: [] for p in self.personas}
                persona_attempts: Dict[str, List[Dict]] = {p: [] for p in self.personas}
                for persona_name, player in self.personas.items():
                    player.consecutive_misses = 0
                    player.solved_words = []
                    LIMIT = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}
                    for entry in entries:
                        if player.consecutive_misses >= LIMIT[persona_name]:
                            break
                        word = entry["word"]
                        clue = entry["clue"]
                        length = len(word)
                        crossing = self._compute_crossings_for_entry(entry, entries, persona_results[persona_name])
                        guess = player.solve_clue(clue, length, context_articles, crossing)
                        is_correct = guess == word
                        player.record_outcome(is_correct, word)
                        wids = grid_word_ids(grid_data["grid"])
                        word_id = wids.get(word, "")
                        persona_attempts[persona_name].append({
                            "word": word_id,
                            "guess": guess if guess else ""
                        })
                        if is_correct:
                            persona_results[persona_name].append(word)

                # 4. Evaluate and persist
                eval_results = self.evaluator.evaluate_and_persist_run(run_id, persona_results, len(entries))

                # 5. Analyze feedback and update strategy with per-persona counts
                feedback = analyze_round(eval_results, entries)
                prev_strategy = self.creator.strategy
                solved_counts = {p: len(v) for p, v in persona_results.items()}
                penalties = {p: eval_results[p]["distance_penalty"] for p in eval_results}
                new_strategy = update_strategy(prev_strategy, feedback, solved_counts)

                # Log improvement
                log_improvement(r, feedback, new_strategy, solved_counts, penalties)

                self.learning_state[f"round_{r}"] = {
                    "feedback": feedback,
                    "previous_strategy": prev_strategy,
                    "updated_strategy": new_strategy,
                    "reason": new_strategy.get("reason", ""),
                    "solved_counts": solved_counts,
                    "penalties": penalties,
                }
                self.creator.strategy = new_strategy
                experiment_service.save_learning_state(experiment_id, self.learning_state)

                improvement_log.append({
                    "round": r,
                    "date": current_date.isoformat(),
                    "snapshot_id": str(snapshot_id),
                    "run_id": str(run_id),
                    "evaluation": eval_results,
                    "solved_counts": solved_counts,
                    "penalties": penalties,
                    "strategy": new_strategy,
                })

            except Exception as e:
                logger.error(f"Round {r} failed: {e}")
                improvement_log.append({"round": r, "error": str(e)})
                # do not mark completed on failure
                experiment_service.mark_failed(experiment_id)
                return improvement_log

            current_date = current_date + timedelta(days=1)

        experiment_service.mark_completed(experiment_id)
        return improvement_log

    def generate_final_puzzles(self, dates: List, experiment_id: Any = None, output_dir: str = "final_puzzles") -> List[str]:
        """Ingest news for each date, build a puzzle with the (optionally learned) strategy,
        have all personas play it, and export it."""
        logger.info(f"Generating {len(dates)} final puzzles")
        if experiment_id is not None:
            from src.db.services import experiment_service
            exp = experiment_service.get_experiment(experiment_id)
            if exp and getattr(exp, "learning_state", None):
                # use last round's updated strategy
                states = exp.learning_state or {}
                last = None
                for k in sorted(states):
                    last = states[k]
                if last and "updated_strategy" in last:
                    self.creator.strategy = last["updated_strategy"]

        exported = []
        for idx, d in enumerate(dates, start=1):
            try:
                snapshot_id = self.ingestor.ingest_to_db(d, snapshot_type="evaluation")
                articles = list(__import__("src.db.services.article_service", fromlist=["article_service"]).list_articles(snapshot_id))
                result = self.creator.construct_puzzle(snapshot_id)
                if result is None:
                    raise RuntimeError("Failed to construct puzzle")
                run_id = result["run_id"]
                grid_data = dict(result["grid_data"])
                entries = grid_data["entries"]

                persona_results = {p: [] for p in self.personas}
                persona_attempts = {p: [] for p in self.personas}
                for persona_name, player in self.personas.items():
                    player.consecutive_misses = 0
                    player.solved_words = []
                    LIMIT = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}
                    for entry in entries:
                        if player.consecutive_misses >= LIMIT[persona_name]:
                            break
                        word = entry["word"]
                        crossing = self._compute_crossings_for_entry(entry, entries, persona_results[persona_name])
                        guess = player.solve_clue(entry["clue"], len(word), articles, crossing)
                        is_correct = guess == word
                        player.record_outcome(is_correct, word)
                        wids = grid_word_ids(grid_data["grid"])
                        word_id = wids.get(word, "")
                        persona_attempts[persona_name].append({"word": word_id, "guess": guess if guess else ""})
                        if is_correct:
                            persona_results[persona_name].append(word)

                self.evaluator.evaluate_and_persist_run(run_id, persona_results, len(entries))
                out_path = f"{output_dir}/final-{idx}.json"
                grid_data["puzzle_id"] = f"final-{idx}"
                if export_puzzle_run(run_id, out_path, persona_attempts=persona_attempts,
                                     puzzle_id=f"final-{idx}"):
                    exported.append(out_path)
            except Exception as e:
                logger.error(f"Final puzzle {idx} failed: {e}")
        return exported

    def _compute_crossings_for_entry(self, entry, entries, solved_words):
        """Return dict of position->letter for a target entry from solved perpendicular words."""
        crossing = {}
        solved_set = set(solved_words)
        for se in entries:
            if se["word"] not in solved_set or se is entry:
                continue
            if se["direction"] == entry["direction"]:
                continue
            # one across, one down
            if entry["direction"] == "across":
                a, d = entry, se
            else:
                a, d = se, entry
            # intersection: across row r, across cols c..c+len-1 ; down col c, down rows r..r+len-1
            # across start (a_row, a_col), down start (d_row, d_col)
            if a["start_row"] < d["start_row"] or a["start_row"] >= d["start_row"] + len(d["word"]):
                continue
            if d["start_col"] < a["start_col"] or d["start_col"] >= a["start_col"] + len(a["word"]):
                continue
            # position in across
            pos_in_across = d["start_col"] - a["start_col"]
            # position in down
            pos_in_down = a["start_row"] - d["start_row"]
            if 0 <= pos_in_across < len(a["word"]) and 0 <= pos_in_down < len(d["word"]):
                letter = d["word"][pos_in_down]
                if entry is a:
                    crossing[pos_in_across] = letter
                else:
                    crossing[pos_in_down] = letter
        return crossing

    def _compute_crossings(self, entries, solved_words):
        # returns per-entry crossing map keyed by id(entry); orchestrator calls per entry
        return solved_words
