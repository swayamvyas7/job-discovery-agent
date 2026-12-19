from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field

class SearchStartRequest(BaseModel):
    profile_id: Optional[str] = Field("india_non_technical_mid_entry", description="Profile ID from search_profiles.json")
    keywords: Optional[List[str]] = Field(None, description="Optional override keywords")
    locations: Optional[List[str]] = Field(None, description="Optional override locations")
    sources: Optional[List[str]] = Field(None, description="Optional override sources")
    results_wanted: Optional[int] = Field(20, description="Results wanted per query")
    hours_old: Optional[int] = Field(168, description="Max age in hours (e.g. 168 = 7 days)")
    work_mode: Optional[str] = Field(None, description="'remote' keeps only remote jobs; other values do not filter")
    min_relevance_score: Optional[float] = Field(None, ge=0.0, le=1.0, description="Override profile min_relevance_score (0-1)")
    run_in_background: Optional[bool] = Field(False, description="Whether to execute asynchronously")

class SearchStartResponse(BaseModel):
    search_id: str
    status: str
    message: str
    total_found: int = 0
    new_jobs_added: int = 0
    duplicates_skipped: int = 0
    filtered_irrelevant: int = 0
    errors_count: int = 0
    duration_seconds: float = 0.0

class SearchHistoryResponse(BaseModel):
    id: str
    search_term: str
    category: Optional[str] = None
    location: Optional[str] = None
    sources_queried: str
    total_found: int
    new_jobs_added: int
    duplicates_skipped: int
    errors_count: int
    created_at: datetime
    duration_seconds: float
    status: str
    error_summary: Optional[str] = None
