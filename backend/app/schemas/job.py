from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, HttpUrl, ConfigDict

class JobSourceReferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_name: str
    source_job_id: Optional[str] = None
    source_url: str
    discovered_at: datetime


class JobBase(BaseModel):
    title: str = Field(..., description="Job title")
    company: str = Field(..., description="Company name")
    category: Optional[str] = Field("General / Non-Technical", description="Job category")
    description: Optional[str] = Field(None, description="Full or summary job description")
    qualifications: Optional[str] = Field(None, description="Required education or skills")
    experience_requirements: Optional[str] = Field(None, description="Required years or level of experience")
    location: Optional[str] = Field(None, description="City, region or Remote")
    country: Optional[str] = Field("India", description="Country name")
    work_mode: Optional[str] = Field("unknown", description="onsite, hybrid, remote, or unknown")
    employment_type: Optional[str] = Field("unknown", description="full-time, part-time, contract, internship, unknown")
    salary_range: Optional[str] = Field(None, description="Salary range string")
    currency: Optional[str] = Field(None, description="Currency code (e.g. INR, USD)")
    publication_date: Optional[datetime] = Field(None, description="Actual publication date (never fabricated)")
    source_updated_date: Optional[datetime] = Field(None, description="Date source updated the listing")
    source_platform: str = Field(..., description="Source platform (e.g. greenhouse, lever, ashby, linkedin, indeed, naukri, openclaw_web)")
    original_url: str = Field(..., description="Original URL where job was listed")
    application_url: Optional[str] = Field(None, description="Direct application page URL")
    verification_status: Optional[str] = Field("unverified", description="verified, possibly_active, expired, unverified")


class JobCreate(JobBase):
    pass


class JobImportItem(BaseModel):
    """Payload format accepted when OpenClaw or an external scraper imports a discovered vacancy."""
    title: str
    company: str
    category: Optional[str] = None
    description: Optional[str] = None
    qualifications: Optional[str] = None
    experience_requirements: Optional[str] = None
    location: Optional[str] = None
    country: Optional[str] = "India"
    work_mode: Optional[str] = None
    employment_type: Optional[str] = None
    salary_range: Optional[str] = None
    currency: Optional[str] = None
    publication_date: Optional[datetime] = None
    source_updated_date: Optional[datetime] = None
    source_platform: str
    original_url: str
    application_url: Optional[str] = None
    verification_status: Optional[str] = "unverified"
    notes: Optional[str] = ""


class JobImportRequest(BaseModel):
    jobs: List[JobImportItem]
    # Optional search context. When keywords are given, imported jobs must pass
    # the same relevance gate as scraped ones (recommended for LLM agents).
    keywords: Optional[List[str]] = None
    locations: Optional[List[str]] = None
    profile_id: Optional[str] = None


class JobUpdate(BaseModel):
    application_status: Optional[str] = Field(
        None,
        description="Not reviewed, Shortlisted, Interested, Applied, Interview, Rejected, Offer, Not relevant"
    )
    notes: Optional[str] = Field(None, description="User tracking notes")
    is_active: Optional[bool] = None
    verification_status: Optional[str] = None


class JobResponse(JobBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    first_discovered_at: datetime
    last_verified_at: datetime
    application_status: str
    notes: str
    canonical_id: str
    is_active: bool
    is_new: bool
    relevance_score: Optional[float] = None
    match_reason: Optional[str] = None
    sources: List[JobSourceReferenceResponse] = []


class JobListResponse(BaseModel):
    total: int
    items: List[JobResponse]
    limit: int
    offset: int
