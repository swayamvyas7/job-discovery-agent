import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, Float, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.database.base import Base

class SearchHistory(Base):
    """
    Audit log of all searches initiated manually or via scheduled OpenClaw runs.
    """
    __tablename__ = "search_history"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"search_{uuid.uuid4().hex[:12]}")
    search_term: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    sources_queried: Mapped[str] = mapped_column(String(255), nullable=False)
    total_found: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    new_jobs_added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicates_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    errors_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="completed", nullable=False) # completed, failed, partial
    error_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
