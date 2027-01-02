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

from .llm import complete_json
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
    article_id: str


class CandidateResponse(BaseModel):
    candidates: List[Candidate] = Field(default_factory=list)


class NoCandidatesError(ValueError):
    """Raised when the LLM returns no valid candidates."""


def _normalize_article_id(value: str) -> Optional[str]:
    """Return a canonical uuid string, or None if not a valid UUID."""
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def _plain(text: str) -> str:
    """Lower-case, straighten quotes and collapse whitespace before comparing."""
    text = text.translate(str.maketrans("\u2018\u2019\u201c\u201d", "''\"\""))
    return " ".join(text.lower().split())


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
    def __init__(self, model: Optional[str] = None, creator_version: str = "v1", strategy: Optional[dict] = None):
        self.model = model or os.getenv("LLM_MODEL")
        if not self.model:
            raise ValueError("LLM_MODEL environment variable must be set to a free-tier model (e.g. gemini/gemini-1.5-flash)")
        self.creator_version = creator_version
        self.strategy = strategy or {}
        logger.info(f"AICreator using model: {self.model}")

    def _strategy_suffix(self) -> str:
        try:
            from .learning import strategy_prompt_suffix
            return strategy_prompt_suffix(self.strategy)
        except Exception:
            return ""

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
        # Require a valid UUID source article; never default to an arbitrary article.
        # The candidate's own article_id must also be a valid UUID matching the expected.
        normalized_candidate_article_id = _normalize_article_id(c.article_id)
        normalized_article_id = _normalize_article_id(article_id)
        if normalized_candidate_article_id is None or normalized_article_id is None:
            logger.warning(f"Rejecting candidate '{word}' with invalid article_id: {c.article_id!r}")
            return None
        if normalized_candidate_article_id != normalized_article_id:
            logger.warning(f"Rejecting candidate '{word}' with mismatched article_id: {c.article_id!r} != {article_id!r}")
            return None
        return {
            "word": word,
            "clue": c.clue.strip(),
            "evidence": c.evidence.strip(),
            "article_id": normalized_candidate_article_id,
        }

    def generate_candidates(self, snapshot_id) -> List[dict]:
        articles = article_service.list_articles(snapshot_id)
        if not articles:
            raise NoCandidatesError(f"No articles found for snapshot {snapshot_id}")
        all_candidates: List[dict] = []

        # Map every valid UUID article ID to the set of article contents for evidence verification.
        valid_ids = {str(a.id): a for a in articles if _normalize_article_id(a.id) is not None}

        # Batch articles into a single LLM call to reduce quota usage.
        batch_size = 4
        for i in range(0, len(articles), batch_size):
            batch = articles[i:i + batch_size]
            article_blocks = []
            for a in batch:
                content = a.extracted_content or a.title or ""
                article_blocks.append(
                    f"Article ID: {a.id}\nTopic: {a.topic}\nTitle: {a.title}\nContent: {content[:1200]}"
                )
            prompt = (
                "You are a crossword puzzle assistant. From the following news articles, "
                "extract up to 3 crossword-appropriate words per article (3-9 uppercase letters). "
                "For each word provide a clue that does NOT reveal the answer directly, and "
                "a verbatim evidence quote from that article's text (at least 40 characters). "
                'Return only JSON shaped like {"candidates": [{"word": "...", "clue": "...", '
                '"evidence": "...", "article_id": "..."}]}. Copy article_id exactly.\n\n'
                + "\n\n---\n\n".join(article_blocks)
                + self._strategy_suffix()
            )

            try:
                raw = complete_json(self.model, prompt)
                parsed = CandidateResponse.model_validate_json(raw)
            except RuntimeError:
                raise
            except Exception as e:
                logger.error(f"LLM candidate extraction failed for batch: {e}")
                continue

            for cand in parsed.candidates:
                # Reject candidates whose source article is not part of this snapshot.
                normalized_article_id = _normalize_article_id(cand.article_id)
                if normalized_article_id not in valid_ids:
                    logger.warning(f"Rejecting candidate '{cand.word}' with unverifiable article_id: {cand.article_id!r}")
                    continue

                matched_article = valid_ids[normalized_article_id]
                content = _plain(matched_article.extracted_content or matched_article.title or "")
                evidence_lower = _plain(cand.evidence)
                if len(evidence_lower) < 40:
                    logger.warning(f"Rejecting candidate '{cand.word}': evidence too short ({len(evidence_lower)} chars)")
                    continue
                if evidence_lower not in content:
                    logger.warning(f"Rejecting candidate '{cand.word}': evidence not verifiable in source article")
                    continue

                validated = self._validate_candidate(cand, normalized_article_id)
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
                "evidence": cmeta.get("evidence", ""),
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
            "run_id": run.id,
            "grid_data": grid_data,
        }
