"""
Orchestrator for the 5-round training and improvement loop.
"""

import logging
from datetime import date, timedelta
from typing import List
from .news_models import NewsSnapshot
from .news_ingestion import NewsIngestor
from .crossword_engine import CrosswordEngine
from .ai_creator import AICreator
from .player_personas import PersonaPlayer
from .evaluator import CrosswordEvaluator

logger = logging.getLogger(__name__)

class TrainingOrchestrator:
    def __init__(self, start_date: date, rounds: int = 5):
        self.start_date = start_date
        self.rounds = rounds
        self.ingestor = NewsIngestor()
        self.evaluator = CrosswordEvaluator()

    def run_training_experiment(self, search_tool_fn) -> List[Dict]:
        logger.info(f"Starting {self.rounds}-round training experiment...")
        improvement_log = []

        current_date = self.start_date
        for r in range(1, self.rounds + 1):
            logger.info(f"=== Training Round {r} (Date: {current_date}) ===")

            # 1. Ingest news for this date
            snapshot = self.ingestor.load_snapshot(current_date)
            if not snapshot:
                snapshot = self.ingestor.ingest_real_news(current_date, search_tool_fn)

            # 2. Generate Crossword (placeholder for now until full candidate pool is integrated)
            # In full pipeline, AICreator extracts candidates from snapshot, CrosswordEngine builds 9x9 grid

            # 3. Simulate Player Personas
            personas = ["sports", "entertainment", "current_affairs"]
            round_results = []

            for p_name in personas:
                player = PersonaPlayer(p_name, model_client=None)
                # Simulation steps go here...
                # For baseline, let's record a mock evaluation
                eval_res = self.evaluator.evaluate_gameplay(p_name, solved_words=["WORD1", "WORD2"], total_words=8)
                round_results.append(eval_res)

            improvement_log.append({
                "round": r,
                "news_date": current_date.isoformat(),
                "results": round_results
            })

            # Move to next day for next round
            current_date += timedelta(days=1)

        return improvement_log
