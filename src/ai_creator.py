"""
AI Creator for crossword candidate extraction and puzzle construction.

Uses LiteLLM as a unified LLM interface. LLM model is read from LLM_MODEL
env var (default: gemini/gemini-1.5-flash-latest). API keys are expected in
environment variables (e.g. GEMINI_API_KEY, GROQ_API_KEY, OPENAI_API_KEY).
"""
import logging
import os
import re
import uuid
from typing import List, Optional, Dict

import litellm
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from src.crossword_engine import CrosswordEngine
from src.db.services import article_service, puzzle_service
from src.news_models import CrosswordEntry, CrosswordGrid

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Candidate(BaseModel):
    word: str
    clue: str
    evidence: str


class CandidateResponse(BaseModel):
    candidates: List[Candidate] = Field(default_factory=list)


def _leaks_answer(clue: str, answer: str) -> bool:
    clue_lower = clue.lower()
    answer_lower = answer.lower()
    if answer_lower in clue_lower:
        return True
    # check for spaces between letters
    spaced = " ".join(answer_lower)
    if spaced in clue_lower:
        return True
    return False


class AICreator:
    def __init__(self, model: Optional[str] = None, creator_version: str = "v1"):
        self.model = model or os.getenv("LLM_MODEL", "gemini/gemini-1.5-flash")
        self.creator_version = creator_version
        logger.info(f"AICreator using model: {self.model}")

    def _validate_candidate(self, c: Candidate, article_id) -> Optional[dict]:
        word = c.word.strip().upper()
        if not re.fullmatch(r"[A-Z]+", word):
            return None
        if len(word) < 3 or len(word) > 9:
            return None
        if not c.clue or not c.evidence:
            return None
        if _leaks_answer(c.clue, word):
            return None
        return {
            "word": word,
            "clue": c.clue.strip(),
            "evidence": c.evidence.strip(),
            "article_id": str(article_id),
        }

    def generate_candidates(self, snapshot_id) -> List[dict]:
        articles = article_service.list_articles(snapshot_id)
        all_candidates: List[dict] = []

        # Batch articles into a single LLM call to reduce quota usage.
        batch_size = 4
        for i in range(0, len(articles), batch_size):
            batch = articles[i:i + batch_size]
            article_blocks = []
            for a in batch:
                content = a.extracted_content or a.title or ""
                article_blocks.append(
                    f"Article ID: {a.id}\nTitle: {a.title}\nContent: {content[:1500]}"
                )
            prompt = (
                "You are a crossword puzzle assistant. From the following news articles, "
                "extract up to 3 crossword-appropriate words per article (3-9 uppercase letters). "
                "For each word provide a clue that does NOT reveal the answer directly, and "
                "evidence (a short quote) supporting it. Return JSON matching the schema.\n\n"
                + "\n\n---\n\n".join(article_blocks)
            )

            try:
                response = litellm.completion(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    response_format={"type": "json_object"},
                    max_retries=3,
                )
                raw = response.choices[0].message.content
                parsed = CandidateResponse.model_validate_json(raw)
            except Exception as e:
                logger.error(f"LLM candidate extraction failed for batch: {e}")
                continue

            # Map candidates back to article ids heuristically: re-ask per article not possible;
            # We preserve article_id by attempting to match evidence to article content.
            for cand in parsed.candidates:
                # assign to the article whose content contains evidence substring
                matched_article = None
                for a in batch:
                    content = (a.extracted_content or a.title or "").lower()
                    if cand.evidence and cand.evidence.lower()[:40] in content:
                        matched_article = a
                        break
                if matched_article is None and batch:
                    matched_article = batch[0]
                validated = self._validate_candidate(cand, matched_article.id)
                if validated:
                    all_candidates.append(validated)

        # dedupe by word
        seen = set()
        deduped = []
        for c in all_candidates:
            if c["word"] in seen:
                continue
            seen.add(c["word"])
            deduped.append(c)
        return deduped

    def construct_puzzle(self, snapshot_id) -> Optional[dict]:
        candidates = self.generate_candidates(snapshot_id)
        words = [c["word"] for c in candidates]
        if len(words) < 8:
            logger.warning(f"Only {len(words)} candidates; engine needs 8. Padding not allowed.")

        engine = CrosswordEngine(size=9, word_count=8, min_word_len=3)
        ok = engine.solve(words, max_attempts=100000)
        if not ok or not engine.validate_grid():
            logger.error("Failed to construct valid crossword grid.")
            return None

        entries = engine.get_entries()
        # map word -> candidate meta
        meta_by_word = {c["word"]: c for c in candidates}

        grid_entries = []
        for e in entries:
            cmeta = meta_by_word.get(e["word"], {})
            grid_entries.append({
                "word": e["word"],
                "start_row": e["row"],
                "start_col": e["col"],
                "direction": e["direction"],
                "clue": cmeta.get("clue", ""),
                "article_id": cmeta.get("article_id"),
            })

        grid_data = {
            "size": 9,
            "grid": engine.grid,
            "entries": grid_entries,
        }

        puzzle_id = f"puzzle-{uuid.uuid4()}"
        run = puzzle_service.create_puzzle_run(
            snapshot_id=snapshot_id,
            puzzle_id=puzzle_id,
            creator_version=self.creator_version,
            puzzle_config={"word_count": 8, "size": 9},
            grid_data=grid_data,
        )
        return {
            "puzzle_id": puzzle_id,
            "run_id": str(run.id),
            "grid_data": grid_data,
        }
