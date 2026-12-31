"""
Fixed Player Personas.

Implements the three personas with strict information barriers.
"""

from typing import List, Dict, Optional
from .news_models import Article, NewsSnapshot

class PersonaPlayer:
    def __init__(self, persona_type: str, model_client):
        self.persona_type = persona_type.lower()
        self.model_client = model_client

        # Define persona constraints
        if self.persona_type == "sports":
            self.allowed_full_topics = ["sports"]
            self.max_consecutive_misses = 3
        elif self.persona_type == "entertainment":
            self.allowed_full_topics = ["entertainment", "celebrity", "film", "music"]
            self.max_consecutive_misses = 4
        elif self.persona_type == "current_affairs":
            self.allowed_full_topics = ["current_affairs", "politics", "business", "technology"]
            self.max_consecutive_misses = 6
        else:
            raise ValueError(f"Unknown persona type: {persona_type}")

        self.consecutive_misses = 0
        self.solved_words = []

    def prepare_context(self, article: Article) -> str:
        """
        Prepare news context for this persona based on permissions.
        Full article for allowed topics, headline only for others.
        """
        if article.topic in self.allowed_full_topics:
            return f"TITLE: {article.title}\nCONTENT: {article.content}"
        else:
            return f"TITLE ONLY: {article.title}"

    def solve_clue(self, clue: str, word_length: int, context_articles: List[Article], crossing_letters: Dict[int, str]) -> Optional[str]:
        """
        Attempt to solve a clue given context and known crossing letters.
        """
        if self.consecutive_misses >= self.max_consecutive_misses:
            # Persona gave up!
            return None

        # Build constrained prompt for LLM without leaking answers!
        context_str = "\n---\n".join([self.prepare_context(a) for a in context_articles])

        pattern = ["_"] * word_length
        for pos, letter in crossing_letters.items():
            pattern[pos] = letter
        pattern_str = "".join(pattern)

        # Here we would call the LLM to guess the answer
        # guess = self.model_client.generate(...)
        # For now, return a placeholder
        guess = ""

        return guess

    def record_outcome(self, is_correct: bool, word: str):
        if is_correct:
            self.consecutive_misses = 0
            self.solved_words.append(word)
        else:
            self.consecutive_misses += 1
