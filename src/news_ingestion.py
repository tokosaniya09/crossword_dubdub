"""
News Ingestion Pipeline.

Fetches real news for a specific date, classifies them into topics,
and persists snapshots to PostgreSQL using database services.
"""

import logging
import os
import requests
import trafilatura
from datetime import date, datetime, timedelta
from typing import List, Optional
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
            raise RuntimeError("Cannot fetch news without API key.")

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
            # Added a timeout
            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
            return data.get("articles", [])
        except Exception as e:
            logger.error(f"Error fetching news for {topic}: {e}")
            return []

    def extract_full_content(self, url: str) -> str:
        """
        Fetch full article content using trafilatura.
        """
        try:
            downloaded = trafilatura.fetch_url(url, timeout=5)
            if downloaded:
                content = trafilatura.extract(downloaded, include_comments=False)
                return content if content else ""
            return ""
        except Exception as e:
            logger.warning(f"Failed to extract content from {url}: {e}")
            return ""

    def ingest_to_db(self, news_date: date, snapshot_type: str = "development",
                     experiment_id: Optional[str] = None, round_number: Optional[int] = None) -> Optional[int]:
        """
        Ingest real news and persist to the database.
        """
        snapshot = snapshot_service.create_snapshot(
            puzzle_date=news_date,
            snapshot_type=snapshot_type,
            status="pending",
            experiment_id=experiment_id,
            round_number=round_number,
            expires_at=datetime.utcnow() + timedelta(hours=24) # Policy: 24h DEV_SNAPSHOT_TTL_HOURS
        )
        snapshot_id = snapshot.id
        logger.info(f"Created pending snapshot {snapshot_id} for {news_date}")

        topic_mapping = {
            "sports": "sports",
            "entertainment": "entertainment",
            "politics": "current_affairs",
            "business": "current_affairs",
            "technology": "current_affairs"
        }

        seen_urls = set()

        try:
            for topic_query, target_topic in topic_mapping.items():
                raw_articles = self.fetch_articles(news_date, topic_query)
                for res in raw_articles:
                    url = res.get("url")
                    if not url or url in seen_urls:
                        continue

                    pub_at = res.get("publishedAt")
                    pub_dt = None
                    if pub_at:
                        try:
                            pub_dt = datetime.fromisoformat(pub_at.replace("Z", "+00:00")).date()
                        except ValueError:
                            pass

                    # Validate date: Must match news_date exactly
                    if pub_dt != news_date:
                        logger.debug(f"Skipping article with date mismatch: {pub_dt}")
                        continue

                    seen_urls.add(url)

                    content = self.extract_full_content(url)
                    if content:
                        extraction_status = "success"
                        final_content = content
                    else:
                        extraction_status = "failed"
                        final_content = f"[PARTIAL] {res.get('description', '')}"

                    article_service.insert_article_or_duplicate(
                        snapshot_id=snapshot_id,
                        title=res.get("title", "No Title"),
                        canonical_url=url,
                        topic=target_topic,
                        source_name=res.get("source", {}).get("name", "Unknown"),
                        publication_datetime=datetime.combine(news_date, datetime.min.time()),
                        extracted_content=final_content,
                        extraction_status=extraction_status,
                    )

            snapshot_service.mark_snapshot_completed(snapshot_id, expected_articles=1)
            logger.info(f"Snapshot {snapshot_id} completed successfully.")
            return snapshot_id

        except Exception as e:
            logger.error(f"Ingestion failed: {e}")
            snapshot_service.mark_snapshot_failed(snapshot_id)
            raise # Fail clearly
