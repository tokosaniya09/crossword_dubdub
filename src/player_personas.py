"""
Player Personas with strict information barriers and LiteLLM integration.
"""
import logging
import os
from typing import List, Dict, Optional
import litellm
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from .news_models import Article

load_dotenv()
logger = logging.getLogger(__name__)

class PersonaGuessResponse(BaseModel):
    guess: str = Field(..., description="The guessed word in uppercase letters only, or empty if giving up")

class PersonaPlayer:
    def __init__(self, persona_type: str, model: Optional[str] = None):
        self.persona_type = persona_type.lower()
        self.model = model or os.getenv("LLM_MODEL")
        if not self.model:
            raise ValueError("LLM_MODEL environment variable must be set")

        if self.persona_type == "sports_fan":
            self.allowed_full_topics = ["sports"]
            self.max_consecutive_misses = 3
        elif self.persona_type == "entertainment_fan":
            self.allowed_full_topics = ["entertainment", "celebrity", "film", "music"]
            self.max_consecutive_misses = 4
        elif self.persona_type == "current_affairs_fan":
            self.allowed_full_topics = ["current_affairs", "politics", "business", "technology"]
            self.max_consecutive_misses = 6
        else:
            raise ValueError(f"Unknown persona type: {persona_type}")

        self.consecutive_misses = 0
        self.solved_words: List[str] = []

    def prepare_context(self, article: Article) -> str:
        """
        Prepare news context based on information barriers.
        Full content for allowed topics, headline title only for others.
        NEVER expose answers, evidence, or restricted text.
        """
        if article.topic in self.allowed_full_topics:
            return f"TITLE: {article.title}\nCONTENT: {article.extracted_content or article.title}"
        else:
            return f"TITLE ONLY: {article.title}"

    def solve_clue(self, clue: str, word_length: int, context_articles: List[Article], crossing_letters: Dict[int, str]) -> Optional[str]:
        """
        Attempt to solve a crossword clue using LiteLLM under strict constraints.
        Respects consecutive miss give-up conditions.
        """
        if self.consecutive_misses >= self.max_consecutive_misses:
            logger.info(f"Persona {self.persona_type} has reached max consecutive misses ({self.max_consecutive_misses}) and gives up.")
            return None

        # Build constrained pattern string
        pattern = ["_"] * word_length
        for pos, letter in crossing_letters.items():
            if 0 <= pos < word_length:
                pattern[pos] = letter.upper()
        pattern_str = "".join(pattern)

        # Build permitted news context strictly without leaking answers/evidence
        context_str = "\n---\n".join([self.prepare_context(a) for a in context_articles])

        prompt = (
            f"You are a crossword player persona ({self.persona_type}). "
            f"Solve the crossword clue given the permitted news excerpts and crossing letter pattern.\n\n"
            f"Clue: {clue}\n"
            f"Word Length: {word_length}\n"
            f"Letter Pattern: {pattern_str}\n\n"
            f"Permitted News Context:\n{context_str}\n\n"
            f"Rules:\n"
            f"1. Output ONLY a JSON object with a single key 'guess' containing the uppercase guessed word of exact length {word_length}, matching the pattern.\n"
            f"2. If you cannot solve it or wish to give up, return an empty string for 'guess'.\n"
            f"3. Do not include any explanation."
        )

        try:
            response = litellm.completion(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                max_retries=3,
            )
            raw = response.choices[0].message.content
            parsed = PersonaGuessResponse.model_validate_json(raw)
            guess = parsed.guess.strip().upper()
            if not guess:
                return None  # voluntary abstention
            if len(guess) != word_length:
                return None
            if not guess.isascii() or not guess.isalpha():
                return None
            # validate crossing letters
            for pos, letter in crossing_letters.items():
                if 0 <= pos < word_length and guess[pos] != letter.upper():
                    return None
            return guess
        except Exception as e:
            logger.error(f"Persona {self.persona_type} LLM solve error: {e}")
            return None

    def record_outcome(self, is_correct: bool, word: str):
        if is_correct:
            self.consecutive_misses = 0
            if word not in self.solved_words:
                self.solved_words.append(word)
        else:
            self.consecutive_misses += 1
