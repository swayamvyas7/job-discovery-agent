import uuid
from datetime import datetime
from typing import List, Optional
from sqlalchemy import (
    Column, String, Text, DateTime, Boolean, ForeignKey, Integer, Index, Float
)
from sqlalchemy.orm import relationship, Mapped, mapped_column
from backend.app.database.base import Base

class Job(Base):
    """
    Primary job model containing all 23 required fields, deduplication canonical IDs,
    tracking statuses, and verification history.
    """
    __tablename__ = "jobs"

    # 1. Unique internal job ID
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"job_{uuid.uuid4().hex[:12]}")

    # 2. Job title
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    # 3. Company name
    company: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    # 4. Job category (e.g. HR, Operations, Sales, Marketing, etc.)
    category: Mapped[str] = mapped_column(String(128), default="General / Non-Technical", index=True)

    # 5. Job description
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # 6. Required qualifications
    qualifications: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # 7. Experience requirements (e.g. "0-2 years", "Entry level")
    experience_requirements: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    # 8. Location
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)

    # 9. Country
    country: Mapped[Optional[str]] = mapped_column(String(100), default="India", index=True)

    # 10. Work mode: onsite, hybrid, remote, unknown
    work_mode: Mapped[str] = mapped_column(String(50), default="unknown", index=True)

    # 11. Employment type: full-time, part-time, contract, internship, unknown
    employment_type: Mapped[str] = mapped_column(String(50), default="unknown")

    # 12. Salary range
    salary_range: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    # 13. Currency
    currency: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # 14. Actual publication date (never fabricated; nullable if unknown)
    publication_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)

    # 15. Source's last-updated date
    source_updated_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # 16. First-discovered timestamp
    first_discovered_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    # 17. Last-verified timestamp
    last_verified_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # 18. Job source / primary platform (e.g. lever, greenhouse, ashby, linkedin, indeed, naukri)
    source_platform: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    # 19. Original job URL
    original_url: Mapped[str] = mapped_column(Text, nullable=False)

    # 20. Direct application URL
    application_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # 21. Application status
    # Supported: Not reviewed, Shortlisted, Interested, Applied, Interview, Rejected, Offer, Not relevant
    application_status: Mapped[str] = mapped_column(String(50), default="Not reviewed", nullable=False, index=True)

    # 22. User notes (strictly preserved during re-exports)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # 23. Duplicate / canonical identifier
    canonical_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)

    # Operational & Verification Status
    # Values: verified, possibly_active, expired, unverified
    verification_status: Mapped[str] = mapped_column(String(50), default="unverified", nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_new: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Relevance to the search that found it (0-1) and a human-readable why.
    # Nullable: rows imported before relevance scoring existed have no score.
    relevance_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True, index=True)
    match_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # One job can be referenced across multiple sources
    sources: Mapped[List["JobSourceReference"]] = relationship(
        "JobSourceReference",
        back_populates="job",
        cascade="all, delete-orphan",
        lazy="selectin"
    )

    __table_args__ = (
        Index("ix_job_company_title", "company", "title"),
    )


class JobSourceReference(Base):
    """
    Tracks multiple postings/sources discovered for a single canonical vacancy.
    """
    __tablename__ = "job_source_references"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(64), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    source_job_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    discovered_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    job: Mapped["Job"] = relationship("Job", back_populates="sources")
