"""
Data models for news ingestion and crossword puzzle generation.

These models separate raw news snapshots from puzzle submission format.
"""

from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from typing import Optional, List


@dataclass
class Article:
    """Represents a verified news article."""
    title: str
    url: str
    publication_date: date
    topic: str  # 'sports', 'entertainment', 'current_affairs'
    content: str = ""
    source_name: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["publication_date"] = self.publication_date.isoformat()
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Article":
        d["publication_date"] = date.fromisoformat(d["publication_date"])
        return cls(**d)


@dataclass
class NewsSnapshot:
    """A reproducible snapshot of verified news for a specific date."""
    news_date: date
    articles: List[Article] = field(default_factory=list)

    def get_by_topic(self, topic: str) -> List[Article]:
        return [a for a in self.articles if a.topic == topic]

    def to_dict(self) -> dict:
        return {
            "news_date": self.news_date.isoformat(),
            "articles": [a.to_dict() for a in self.articles],
        }

    @classmethod
    def from_dict(cls, d: dict) -> "NewsSnapshot":
        return cls(
            news_date=date.fromisoformat(d["news_date"]),
            articles=[Article.from_dict(a) for a in d["articles"]],
        )


@dataclass
class CandidateAnswer:
    """A candidate crossword answer extracted from news."""
    word: str
    source_article: Article
    confidence: float = 1.0
    extraction_method: str = "unknown"

    def normalized(self) -> str:
        """Return uppercase word stripped of non-letters."""
        return "".join(c for c in self.word.upper() if c.isalpha())

    def is_valid_length(self, min_len: int = 3) -> bool:
        return len(self.normalized()) >= min_len


@dataclass
class CrosswordEntry:
    """A placed word in the crossword grid."""
    word: str
    start_row: int
    start_col: int
    direction: str  # 'across' or 'down'
    source_article: Article
    clue: str = ""
    clue_evidence: str = ""


@dataclass
class CrosswordGrid:
    """Represents a completed crossword puzzle."""
    size: int = 9
    entries: List[CrosswordEntry] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "size": self.size,
            "entries": [
                {
                    "word": e.word,
                    "start_row": e.start_row,
                    "start_col": e.start_col,
                    "direction": e.direction,
                    "clue": e.clue,
                    "source": e.source_article.to_dict(),
                }
                for e in self.entries
            ],
        }
