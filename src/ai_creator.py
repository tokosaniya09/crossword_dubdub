import logging
import os
from typing import List, Optional
import litellm
from pydantic import BaseModel, Field
from src.db.services import article_service, snapshot_service
from src.news_models import Article, CrosswordEntry
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

class Candidate(BaseModel):
    word: str
    clue: str
    evidence: str

class CandidateResponse(BaseModel):
    candidates: List[Candidate]

class AICreator:
    def __init__(self, model: str = "gemini/gemini-1.5-flash"):
        self.model = model
        # Ensure litellm doesn't fail immediately, API key required at call
        if not os.getenv("GEMINI_API_KEY") and not os.getenv("OPENAI_API_KEY"):
             logger.warning("No LLM API keys found.")

    def generate_candidates(self, snapshot_id: int) -> List[dict]:
        """
        Extract crossword candidates from persisted articles.
        """
        articles = article_service.list_articles(snapshot_id)
        all_candidates = []

        for article in articles:
            content = article.extracted_content or article.title

            prompt = f"""
            Extract 3 crossword-appropriate words (3-9 letters) from the article.
            For each word, generate a clue that does not reveal the answer directly.
            Provide evidence from the text.
            Article Title: {article.title}
            Content: {content}
            """

            try:
                response = litellm.completion(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    response_format=CandidateResponse,
                    max_retries=3
                )
                data = response.choices[0].message.content
                # Handle structured validation via Pydantic model
                # LiteLLM already parses it if schema provided
                all_candidates.extend(data.candidates)
            except Exception as e:
                logger.error(f"Error generating candidates for {article.title}: {e}")

        return all_candidates

    def construct_puzzle(self, snapshot_id: int) -> Optional[dict]:
        """
        Construct a crossword puzzle.
        """
        # Logic to extract candidates then solve using CrosswordEngine
        # ...
        pass
