import json
from datetime import date
from src.crossword_engine import CrosswordEngine

# Generate a valid puzzle matching sample_puzzle.json format
engine = CrosswordEngine(size=9, word_count=8)
words = ["TRAILER", "WICKET", "ALBUM", "BUDGET", "MEDAL", "MERGER", "ACTOR", "SINGER"]
success = engine.solve(words)
print("Solve success:", success)

if success:
    grid_rows = ["".join(row).replace(" ", "#") for row in engine.grid]

    # Construct puzzle dict matching sample_puzzle.json
    puzzle = {
        "puzzle_id": "test-gen-1",
        "news_date": "2026-12-30",
        "grid": grid_rows,
        "words": [],
        "plays": [
            {"persona": "sports_fan", "attempts": [], "gave_up": False, "words_solved": 8},
            {"persona": "entertainment_fan", "attempts": [], "gave_up": False, "words_solved": 8},
            {"persona": "current_affairs_fan", "attempts": [], "gave_up": False, "words_solved": 8}
        ]
    }

    # Populate words metadata correctly
    for i, (r, c, w, d) in enumerate(engine.placed):
        word_id = f"{i+1}{d[0].upper()}"
        puzzle["words"].append({
            "id": word_id,
            "direction": d,
            "row": r + 1,
            "col": c + 1,
            "answer": w,
            "clue": f"X X X {w}", # dummy to avoid containing answer
            "topic": "sports",
            "source": {
                "title": f"News about {w}",
                "url": f"https://example.com/news/{w.lower()}",
                "published_date": "2026-12-30"
            }
        })

        # Add attempts for all personas
        for p in puzzle["plays"]:
            p["attempts"].append({"word": word_id, "guess": w})

    with open("generated_test_puzzle.json", "w") as f:
        json.dump(puzzle, f, indent=2)
    print("Generated puzzle saved to generated_test_puzzle.json")
