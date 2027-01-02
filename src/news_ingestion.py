"""
News Ingestion Pipeline.

Fetches real news for a specific date, classifies them into topics,
and persists snapshots to PostgreSQL using database services.
"""

import logging
import os
from datetime import date, datetime
from typing import List, Optional

import requests
from dotenv import load_dotenv

from src.db.services import article_service, snapshot_service

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

class NewsIngestor:
    def __init__(self):
        self.api_key = os.getenv("NEWS_API_KEY")
        if not self.api_key:
            logger.warning("NEWS_API_KEY not found in environment.")

    def fetch_articles(self, news_date: date, topic: str) -> List[dict]:
        """
        Fetch news articles from NewsAPI.org.
        """
        if not self.api_key:
            logger.error("Cannot fetch news without API key.")
            return []

        url = "https://newsapi.org/v2/everything"
        params = {
            "q": topic,
            "from": news_date.isoformat(),
            "to": news_date.isoformat(),
            "sortBy": "popularity",
            "apiKey": self.api_key,
            "language": "en"
        }

        try:
            response = requests.get(url, params=params)
            response.raise_for_status()
            data = response.json()
            return data.get("articles", [])
        except Exception as e:
            logger.error(f"Error fetching news for {topic}: {e}")
            return []

    def ingest_to_db(self, news_date: date, snapshot_type: str = "development") -> Optional[int]:
        """
        Ingest real news and persist to the database.
        """
        # Create a pending snapshot
        snapshot = snapshot_service.create_snapshot(
            puzzle_date=news_date,
            snapshot_type=snapshot_type,
            status="pending"
        )
        snapshot_id = snapshot.id
        logger.info(f"Created pending snapshot {snapshot_id} for {news_date}")

        # Map to valid topics
        topic_mapping = {
            "sports": "sports",
            "entertainment": "entertainment",
            "politics": "current_affairs",
            "business": "current_affairs",
            "technology": "current_affairs"
        }

        # Deduplicate using canonical_url
        seen_urls = set()

        try:
            for topic_query, target_topic in topic_mapping.items():
                raw_articles = self.fetch_articles(news_date, topic_query)
                for res in raw_articles:
                    url = res.get("url")
                    if not url or url in seen_urls:
                        continue
                    seen_urls.add(url)

                    # Parse publication date if possible
                    pub_at = res.get("publishedAt")
                    pub_dt = None
                    if pub_at:
                        try:
                            # Handle ISO format Z
                            pub_dt = datetime.fromisoformat(pub_at.replace("Z", "+00:00"))
                        except ValueError:
                            pass

                    article_service.insert_article_or_duplicate(
                        snapshot_id=snapshot_id,
                        title=res.get("title", "No Title"),
                        canonical_url=url,
                        topic=target_topic,
                        source_name=res.get("source", {}).get("name", "Unknown"),
                        publication_datetime=pub_dt,
                        extracted_content=res.get("description", ""),
                    )

            # Mark snapshot completed (ensure we have at least one article)
            snapshot_service.mark_snapshot_completed(snapshot_id, expected_articles=1)
            logger.info(f"Snapshot {snapshot_id} completed successfully.")
            return snapshot_id

        except Exception as e:
            logger.error(f"Ingestion failed: {e}")
            snapshot_service.mark_snapshot_failed(snapshot_id)
            return None
