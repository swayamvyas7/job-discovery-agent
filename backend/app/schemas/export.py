from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel

class ExcelExportResponse(BaseModel):
    status: str
    file_path: str
    file_name: str
    total_jobs: int
    new_jobs: int
    tracked_jobs: int
    preserved_notes_count: int
    generated_at: datetime

class SourceHealthResponse(BaseModel):
    source_name: str
    total_attempts: int
    successful_runs: int
    failed_runs: int
    consecutive_failures: int
    status: str # healthy, degraded, failing
    last_error: Optional[str] = None
    last_error_at: Optional[datetime] = None
    last_success_at: Optional[datetime] = None
    last_attempt_at: Optional[datetime] = None

class VerificationRequest(BaseModel):
    job_ids: Optional[List[str]] = None
    recheck_all_active: bool = False
    max_to_check: int = 50

class VerificationResponse(BaseModel):
    total_checked: int
    active_count: int
    expired_count: int
    unknown_count: int
