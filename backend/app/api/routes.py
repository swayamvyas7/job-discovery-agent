import json
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, or_, func

from backend.app.database.session import SessionLocal, get_db
from backend.app.models.job import Job, JobSourceReference
from backend.app.models.search_history import SearchHistory
from backend.app.models.source_health import SourceHealth
from backend.app.schemas.job import (
    JobResponse, JobListResponse, JobImportRequest, JobUpdate
)
from backend.app.schemas.search import (
    SearchStartRequest, SearchStartResponse, SearchHistoryResponse
)
from backend.app.schemas.export import (
    ExcelExportResponse, SourceHealthResponse, VerificationRequest, VerificationResponse
)
from backend.app.services.deduplication import process_and_deduplicate_job
from backend.app.services.search_service import execute_job_search, load_search_profile
from backend.app.services.relevance import build_criteria, score_job
from backend.app.services.excel_exporter import export_excel_workbook
from backend.app.services.verification import verify_active_jobs_batch
from backend.app.config import settings
from backend.app.utils.logger import logger

router = APIRouter()

# ----------------------------------------------------
# Health Check
# ----------------------------------------------------
@router.get("/health", tags=["Health"])
def health_check(db: Session = Depends(get_db)):
    """Health check endpoint confirming backend and SQLite database connectivity."""
    db_status = "connected"
    try:
        db.execute(select(func.count(Job.id))).scalar()
    except Exception as e:
        db_status = f"unhealthy: {e}"

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "timestamp": datetime.utcnow().isoformat(),
        "database": db_status,
        "version": "1.0.0",
        "openclaw_agent": settings.OPENCLAW_AGENT_ID
    }


# ----------------------------------------------------
# Job Search Trigger
# ----------------------------------------------------
@router.post("/api/search/start", response_model=SearchStartResponse, tags=["Search"])
def start_job_search(
    request: SearchStartRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Triggers job discovery across configured sources (ATS APIs and JobSpy boards).
    Can run synchronously or as a background task.
    """
    if request.run_in_background:
        # The request-scoped session is closed once the response is sent, so the
        # background run must open and close its own.
        background_tasks.add_task(_run_search_in_own_session, request)
        return SearchStartResponse(
            search_id="bg_task",
            status="running",
            message="Job search initiated in background."
        )

    return execute_job_search(db, request)


def _run_search_in_own_session(request: SearchStartRequest) -> None:
    db = SessionLocal()
    try:
        execute_job_search(db, request)
    except Exception:
        logger.exception("Background job search failed")
    finally:
        db.close()


# ----------------------------------------------------
# Import Jobs (from OpenClaw or custom crawlers)
# ----------------------------------------------------
@router.post("/api/jobs/import", tags=["Jobs"])
def import_jobs(
    payload: JobImportRequest,
    db: Session = Depends(get_db)
):
    """
    Imports structured job vacancies discovered by OpenClaw or external agents.
    Performs validation, deduplication, relevance filtering, and DB persistence.

    Profile exclusions (technical roles, excluded keywords/companies, seniority,
    required experience) always apply. Pass ``keywords`` (and ``locations``) to
    also require the job to match the role that was searched for.
    """
    added_count = 0
    duplicate_count = 0
    filtered_count = 0
    job_ids = []
    rejected = []

    criteria = build_criteria(
        load_search_profile(payload.profile_id),
        keywords=payload.keywords,
        locations=payload.locations,
    )

    for item in payload.jobs:
        result = score_job(item, criteria)
        if not result.accepted:
            filtered_count += 1
            rejected.append({"title": item.title, "company": item.company, "reason": result.reason})
            continue
        job, is_new, skip_reason = process_and_deduplicate_job(db, item, relevance=result)
        if skip_reason:
            filtered_count += 1
            continue
        if is_new:
            added_count += 1
            job_ids.append(job.id)
        else:
            duplicate_count += 1
            job_ids.append(job.id)

    return {
        "status": "success",
        "imported_total": len(payload.jobs),
        "new_jobs_added": added_count,
        "duplicates_merged": duplicate_count,
        # Kept for backward compatibility; now counts every relevance rejection.
        "filtered_technical_roles": filtered_count,
        "filtered_irrelevant": filtered_count,
        "rejected": rejected,
        "job_ids": job_ids
    }


# ----------------------------------------------------
# List & Filter Jobs
# ----------------------------------------------------
@router.get("/api/jobs", response_model=JobListResponse, tags=["Jobs"])
def list_jobs(
    title: Optional[str] = Query(None, description="Filter by title (case-insensitive substring)"),
    company: Optional[str] = Query(None, description="Filter by company"),
    location: Optional[str] = Query(None, description="Filter by location"),
    country: Optional[str] = Query(None, description="Filter by country"),
    category: Optional[str] = Query(None, description="Filter by job category"),
    source: Optional[str] = Query(None, description="Filter by source platform"),
    work_mode: Optional[str] = Query(None, description="onsite, hybrid, remote, unknown"),
    application_status: Optional[str] = Query(None, description="Application tracking status"),
    verification_status: Optional[str] = Query(None, description="verified, possibly_active, expired, unverified"),
    is_active: Optional[bool] = Query(None, description="Only active vacancies"),
    is_new: Optional[bool] = Query(None, description="Only newly discovered vacancies"),
    min_relevance: Optional[float] = Query(None, ge=0.0, le=1.0, description="Only jobs scored at or above this relevance"),
    sort: str = Query("newest", pattern="^(newest|relevance)$", description="newest (default) or relevance"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)
):
    """Retrieves paginated and filtered list of discovered jobs."""
    query = select(Job)

    if title:
        query = query.where(Job.title.ilike(f"%{title}%"))
    if company:
        query = query.where(Job.company.ilike(f"%{company}%"))
    if location:
        query = query.where(Job.location.ilike(f"%{location}%"))
    if country:
        query = query.where(Job.country.ilike(f"%{country}%"))
    if category:
        query = query.where(Job.category.ilike(f"%{category}%"))
    if source:
        query = query.where(Job.source_platform.ilike(f"%{source}%"))
    if work_mode:
        query = query.where(Job.work_mode == work_mode)
    if application_status:
        query = query.where(Job.application_status == application_status)
    if verification_status:
        query = query.where(Job.verification_status == verification_status)
    if is_active is not None:
        query = query.where(Job.is_active == is_active)
    if is_new is not None:
        query = query.where(Job.is_new == is_new)
    if min_relevance is not None:
        query = query.where(Job.relevance_score >= min_relevance)

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = db.execute(count_query).scalar() or 0

    # Paginate and order by newest first
    if sort == "relevance":
        query = query.order_by(Job.relevance_score.desc().nulls_last(), Job.first_discovered_at.desc())
    else:
        query = query.order_by(Job.first_discovered_at.desc())
    query = query.offset(offset).limit(limit)
    items = db.execute(query).scalars().all()

    return JobListResponse(
        total=total,
        items=items,
        limit=limit,
        offset=offset
    )


# ----------------------------------------------------
# Get Single Job
# ----------------------------------------------------
@router.get("/api/jobs/{job_id}", response_model=JobResponse, tags=["Jobs"])
def get_job(job_id: str, db: Session = Depends(get_db)):
    """Retrieves details of a specific job by its internal ID."""
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


# ----------------------------------------------------
# Update Job Status & Notes
# ----------------------------------------------------
@router.patch("/api/jobs/{job_id}", response_model=JobResponse, tags=["Jobs"])
def update_job(
    job_id: str,
    payload: JobUpdate,
    db: Session = Depends(get_db)
):
    """Updates manual tracking status, user notes, or active status for a job."""
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if payload.application_status is not None:
        job.application_status = payload.application_status
    if payload.notes is not None:
        job.notes = payload.notes
    if payload.is_active is not None:
        job.is_active = payload.is_active
    if payload.verification_status is not None:
        job.verification_status = payload.verification_status

    db.commit()
    db.refresh(job)
    return job


# ----------------------------------------------------
# Verify Job Vacancies
# ----------------------------------------------------
@router.post("/api/jobs/verify", response_model=VerificationResponse, tags=["Verification"])
def verify_jobs(
    payload: VerificationRequest,
    db: Session = Depends(get_db)
):
    """Performs HTTP liveliness checks on active vacancies to verify accessibility and expiry."""
    total, active, expired = verify_active_jobs_batch(db, max_jobs=payload.max_to_check)
    return VerificationResponse(
        total_checked=total,
        active_count=active,
        expired_count=expired,
        unknown_count=total - (active + expired)
    )


# ----------------------------------------------------
# Excel Export
# ----------------------------------------------------
@router.post("/api/export/excel", response_model=ExcelExportResponse, tags=["Export"])
@router.get("/api/export/excel", tags=["Export"])
def export_excel(
    download: bool = Query(False, description="Whether to trigger file download"),
    db: Session = Depends(get_db)
):
    """
    Generates or refreshes the 5-sheet Excel workbook.
    Preserves all user-edited application statuses and notes from any existing file!
    """
    result = export_excel_workbook(db)
    if download:
        return FileResponse(
            path=result["file_path"],
            filename="job_tracker.xlsx",
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    return result


# ----------------------------------------------------
# Search History
# ----------------------------------------------------
@router.get("/api/search/history", response_model=List[SearchHistoryResponse], tags=["Search"])
def get_search_history(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db)
):
    """Returns chronological audit log of previous search executions."""
    query = select(SearchHistory).order_by(SearchHistory.created_at.desc()).limit(limit)
    return db.execute(query).scalars().all()


# ----------------------------------------------------
# Source Health & Errors
# ----------------------------------------------------
@router.get("/api/sources/health", response_model=List[SourceHealthResponse], tags=["Sources"])
@router.get("/api/sources/errors", response_model=List[SourceHealthResponse], tags=["Sources"])
def get_source_health(db: Session = Depends(get_db)):
    """Returns runtime health status, success counts, blocks, and last errors per source."""
    query = select(SourceHealth).order_by(SourceHealth.source_name.asc())
    return db.execute(query).scalars().all()


# ----------------------------------------------------
# Configuration Endpoints
# ----------------------------------------------------
@router.get("/api/config/profiles", tags=["Config"])
def get_profiles():
    """Reads available search profiles from config/search_profiles.json."""
    config_file = settings.CONFIG_DIR / "search_profiles.json"
    if config_file.exists():
        with open(config_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


@router.get("/api/config/companies", tags=["Config"])
def get_companies():
    """Reads company ATS registry from config/companies.json."""
    config_file = settings.CONFIG_DIR / "companies.json"
    if config_file.exists():
        with open(config_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}
