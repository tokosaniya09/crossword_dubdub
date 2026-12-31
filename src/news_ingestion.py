"""
News Ingestion Pipeline.

Fetches real news for a specific date using WebSearch,
classifies them into topics, and persists snapshots.
"""

import os
import json
import logging
from datetime import date, datetime
from typing import List, Dict, Optional
from .news_models import Article, NewsSnapshot

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class NewsIngestor:
    def __init__(self, storage_dir: str = "data/snapshots"):
        self.storage_dir = storage_dir
        os.makedirs(self.storage_dir, exist_ok=True)

    def _get_snapshot_path(self, news_date: date) -> str:
        return os.path.join(self.storage_dir, f"{news_date.isoformat()}.json")

    def load_snapshot(self, news_date: date) -> Optional[NewsSnapshot]:
        path = self._get_snapshot_path(news_date)
        if os.path.exists(path):
            try:
                with open(path, 'r') as f:
                    data = json.load(f)
                    return NewsSnapshot.from_dict(data)
            except Exception as e:
                logger.error(f"Failed to load snapshot for {news_date}: {e}")
        return None

    def save_snapshot(self, snapshot: NewsSnapshot):
        path = self._get_snapshot_path(snapshot.news_date)
        with open(path, 'w') as f:
            json.dump(snapshot.to_dict(), f, indent=2)
        logger.info(f"Saved news snapshot to {path}")

    def ingest_real_news(self, news_date: date, search_tool_fn) -> NewsSnapshot:
        """
        Ingest real news using the provided search tool function.

        Note: In a real implementation, we would call an external API.
        Here, we use the search_tool_fn which wraps Claude's WebSearch capability.
        """
        logger.info(f"Ingesting real news for {news_date}...")

        # We'll perform several searches for different topics
        topics = ["sports", "entertainment", "politics", "business", "technology"]
        all_articles = []

        for topic in topics:
            query = f"top news {topic} {news_date.isoformat()}"
            # The search_tool_fn should return a list of dicts with title, url, snippet/content
            results = search_tool_fn(query)

            for res in results:
                # Map politics/business/tech to 'current_affairs' as per persona rules
                assigned_topic = topic
                if topic in ["politics", "business", "technology"]:
                    assigned_topic = "current_affairs"

                # In a real system, we'd verify the pub date here
                article = Article(
                    title=res.get("title", "No Title"),
                    url=res.get("url", ""),
                    publication_date=news_date,
                    topic=assigned_topic,
                    content=res.get("snippet", ""), # For now using snippet as content
                    source_name=res.get("source", "Web Search")
                )
                all_articles.append(article)

        # Deduplicate by URL
        unique_articles = {a.url: a for a in all_articles if a.url}.values()

        snapshot = NewsSnapshot(news_date=news_date, articles=list(unique_articles))
        self.save_snapshot(snapshot)
        return snapshot
