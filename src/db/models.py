"""
SQLAlchemy 2.0 models for the crossword persistence layer.

Phase B: Models and relationships only. No migrations, repositories, or services.
"""

import uuid
from datetime import datetime, date
from typing import Optional, List

from sqlalchemy import (
    String,
    Text,
    Integer,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .config import Base


def _uuid():
    return uuid.uuid4()


class ExperimentRun(Base):
    __tablename__ = "experiment_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    experiment_name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    learning_state: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    __table_args__ = (
        CheckConstraint("status IN ('pending','running','completed','failed')", name="ck_experiment_status"),
    )

    # Experiment deletion must NOT cascade to snapshots/puzzle runs (FK ON DELETE SET NULL).
    # ORM deletion preserves child rows and nulls their experiment_id.
    news_snapshots: Mapped[List["NewsSnapshot"]] = relationship(
        "NewsSnapshot", back_populates="experiment", cascade="save-update, merge", passive_deletes=True
    )
    puzzle_runs: Mapped[List["PuzzleRun"]] = relationship(
        "PuzzleRun", back_populates="experiment", cascade="save-update, merge", passive_deletes=True
    )


class NewsSnapshot(Base):
    __tablename__ = "news_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    puzzle_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    snapshot_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    experiment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("experiment_runs.id", ondelete="SET NULL"), nullable=True
    )
    round_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ingestion_metadata: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    __table_args__ = (
        CheckConstraint("snapshot_type IN ('development','training','evaluation')", name="ck_snapshot_type"),
        CheckConstraint("status IN ('pending','completed','failed')", name="ck_snapshot_status"),
        Index("ix_news_snapshots_experiment_id", "experiment_id"),
    )

    experiment: Mapped[Optional[ExperimentRun]] = relationship("ExperimentRun", back_populates="news_snapshots")
    articles: Mapped[List["Article"]] = relationship(
        "Article", back_populates="snapshot", cascade="all, delete-orphan", passive_deletes=True
    )
    puzzle_runs: Mapped[List["PuzzleRun"]] = relationship(
        "PuzzleRun", back_populates="snapshot", passive_deletes=False
    )


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("news_snapshots.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    publication_datetime: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    publication_timezone: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    topic: Mapped[str] = mapped_column(String(32), nullable=False)
    extracted_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    extraction_status: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("snapshot_id", "canonical_url", name="uq_article_snapshot_url"),
        CheckConstraint(
            "topic IN ('sports','entertainment','current_affairs','other')",
            name="ck_article_topic",
        ),
        CheckConstraint(
            "extraction_status IN ('success','failed')",
            name="ck_article_extraction_status",
        ),
        Index("ix_articles_snapshot_id", "snapshot_id"),
        Index("ix_articles_publication_datetime", "publication_datetime"),
        Index("ix_articles_topic", "topic"),
    )

    snapshot: Mapped[NewsSnapshot] = relationship("NewsSnapshot", back_populates="articles")


class PuzzleRun(Base):
    __tablename__ = "puzzle_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("news_snapshots.id", ondelete="RESTRICT"), nullable=False
    )
    experiment_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("experiment_runs.id", ondelete="SET NULL"), nullable=True
    )
    puzzle_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="generated")
    creator_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    puzzle_config: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    grid_data: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    evaluation_results: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("status IN ('generated','evaluating','completed')", name="ck_puzzle_status"),
        Index("ix_puzzle_runs_snapshot_id", "snapshot_id"),
        Index("ix_puzzle_runs_experiment_id", "experiment_id"),
    )

    snapshot: Mapped[NewsSnapshot] = relationship("NewsSnapshot", back_populates="puzzle_runs")
    experiment: Mapped[Optional[ExperimentRun]] = relationship("ExperimentRun", back_populates="puzzle_runs")


class CleanupLog(Base):
    __tablename__ = "cleanup_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=func.now())
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_dry_run: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    deleted_snapshots_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deleted_articles_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    execution_metadata: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    __table_args__ = (
        CheckConstraint("status IN ('success','failed')", name="ck_cleanup_status"),
    )
