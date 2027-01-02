"""CLI for news ingestion and crossword generation."""
import argparse
import sys
from datetime import date

from src.news_ingestion import NewsIngestor
from src.ai_creator import AICreator


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Crossword Dubdub CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    ing = sub.add_parser("ingest", help="Ingest news into a snapshot")
    ing.add_argument("--date", required=True, help="YYYY-MM-DD")
    ing.add_argument("--type", default="development", choices=["development", "training", "evaluation"])

    gen = sub.add_parser("generate", help="Generate a crossword from a snapshot")
    gen.add_argument("--snapshot-id", required=True)
    gen.add_argument("--model", default=None)

    train = sub.add_parser("train", help="Run 5-round training experiment")
    train.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    train.add_argument("--rounds", type=int, default=5)
    train.add_argument("--model", default=None)

    final = sub.add_parser("final", help="Generate 3 final puzzles from a completed experiment")
    final.add_argument("--experiment-id", required=True, help="Experiment UUID")
    final.add_argument("--output-dir", default="final_puzzles", help="Output directory")

    args = parser.parse_args(argv)

    if args.cmd == "ingest":
        ingestor = NewsIngestor()
        d = date.fromisoformat(args.date)
        sid = ingestor.ingest_to_db(d, snapshot_type=args.type)
        print(f"Snapshot ID: {sid}")
        return 0

    if args.cmd == "generate":
        creator = AICreator(model=args.model)
        result = creator.construct_puzzle(args.snapshot_id)
        if result is None:
            print("Failed to generate puzzle.", file=sys.stderr)
            return 1
        print(f"Puzzle ID: {result['puzzle_id']}")
        print(f"Run ID: {result['run_id']}")
        return 0

    if args.cmd == "train":
        from datetime import date
        from .orchestrator import TrainingOrchestrator
        start = date.fromisoformat(args.start_date)
        orch = TrainingOrchestrator(start, rounds=args.rounds, model=args.model)
        log = orch.run_training_experiment(search_tool_fn=None)
        print("Training complete:")
        for entry in log:
            print(entry)
        return 0

    if args.cmd == "final":
        import uuid
        from .orchestrator import TrainingOrchestrator
        exp_id = uuid.UUID(args.experiment_id)
        # Create a dummy orchestrator to access generate_final_puzzles
        orch = TrainingOrchestrator(date.today(), rounds=0, model=None)
        exported = orch.generate_final_puzzles(exp_id, args.output_dir)
        print(f"Exported {len(exported)} final puzzles to {args.output_dir}:")
        for p in exported:
            print(f"  {p}")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
