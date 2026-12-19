import hashlib
import re
from datetime import datetime
from typing import TYPE_CHECKING, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import select, or_

from backend.app.models.job import Job, JobSourceReference
from backend.app.schemas.job import JobImportItem
from backend.app.utils.url_helper import canonicalize_url
from backend.app.utils.normalizer import (
    normalize_company, normalize_title, normalize_work_mode,
    normalize_employment_type, parse_publication_date
)
from backend.app.utils.synonyms import classify_job_category, is_technical_job
from backend.app.utils.logger import logger

if TYPE_CHECKING:
    from backend.app.services.relevance import RelevanceResult

def generate_canonical_id(
    company: str,
    title: str,
    location: Optional[str] = None,
    canonical_url: Optional[str] = None,
    source_job_id: Optional[str] = None
) -> str:
    """
    Generates a deterministic canonical identifier for deduplication.
    
    If a direct ATS or official URL with unique path/ID exists, that anchors the hash.
    Otherwise, builds a composite slug from normalized company, normalized title,
    and normalized location.
    """
    norm_comp = normalize_company(company).lower()
    norm_title = normalize_title(title).lower()

    # Normalize location to avoid minor city/country variations
    loc_part = ""
    if location:
        loc_clean = re.sub(r"[^\w\s]", " ", str(location).lower()).strip()
        loc_words = [w for w in loc_clean.split() if w not in {"india", "remote", "hybrid", "onsite", "in", "the"}]
        loc_part = loc_words[0] if loc_words else ""

    # Primary composite key
    composite_key = f"{norm_comp}::{norm_title}::{loc_part}"
    hash_digest = hashlib.sha256(composite_key.encode("utf-8")).hexdigest()[:16]
    return f"can_{hash_digest}"


def process_and_deduplicate_job(
    db: Session,
    item: JobImportItem,
    relevance: Optional["RelevanceResult"] = None
) -> Tuple[Job, bool, Optional[str]]:
    """
    Validates, normalizes, deduplicates, and stores or updates a job vacancy.
    
    Returns:
        (job_record, is_new, skip_reason)
        - is_new: True if newly inserted, False if merged/updated
        - skip_reason: Non-empty string if the job was filtered out (e.g. technical role)

    ``relevance`` is the caller's already-computed relevance result; when given,
    its score and reason are stored on the job (merges keep the best score).
    """
    # 1. Technical role filter check
    is_tech, matched_pattern = is_technical_job(item.title, item.description)
    if is_tech:
        logger.debug(f"Filtered technical job: '{item.title}' (matched: {matched_pattern})")
        return None, False, f"Excluded technical position: {matched_pattern}"

    # 2. Normalization
    clean_title = normalize_title(item.title)
    clean_company = normalize_company(item.company)
    clean_orig_url = canonicalize_url(item.original_url)
    clean_app_url = canonicalize_url(item.application_url) if item.application_url else clean_orig_url

    clean_work_mode = normalize_work_mode(
        location_text=item.location,
        title_text=item.title,
        description_text=item.description
    ) if not item.work_mode or item.work_mode == "unknown" else item.work_mode

    clean_emp_type = normalize_employment_type(item.employment_type)
    clean_category = classify_job_category(clean_title, item.description, item.category)
    parsed_pub_date = parse_publication_date(item.publication_date)

    # 3. Canonical ID calculation
    canon_id = generate_canonical_id(
        company=clean_company,
        title=clean_title,
        location=item.location,
        canonical_url=clean_orig_url
    )

    # 4. Check for existing record by canonical_id OR canonical URL
    query = select(Job).where(
        or_(
            Job.canonical_id == canon_id,
            Job.original_url == clean_orig_url,
            Job.application_url == clean_app_url
        )
    )
    existing_job = db.execute(query).scalars().first()

    if existing_job:
        # Existing job: Merge / update non-destructive fields
        # NEVER overwrite user application_status or notes
        # Seen again on a live listing just now (publication_date is not a check time).
        existing_job.last_verified_at = datetime.utcnow()
        existing_job.is_active = True
        if relevance is not None and (
            existing_job.relevance_score is None or relevance.score > existing_job.relevance_score
        ):
            existing_job.relevance_score = relevance.score
            existing_job.match_reason = relevance.reason[:255]

        # Enrich missing description or qualifications
        if not existing_job.description and item.description:
            existing_job.description = item.description
        if not existing_job.qualifications and item.qualifications:
            existing_job.qualifications = item.qualifications
        if not existing_job.salary_range and item.salary_range:
            existing_job.salary_range = item.salary_range
            existing_job.currency = item.currency

        # Check if this source reference is already recorded
        has_source = any(
            s.source_name.lower() == item.source_platform.lower() and s.source_url == clean_orig_url
            for s in existing_job.sources
        )
        if not has_source:
            new_ref = JobSourceReference(
                job_id=existing_job.id,
                source_name=item.source_platform,
                source_url=clean_orig_url,
                source_job_id=None
            )
            db.add(new_ref)

        db.commit()
        db.refresh(existing_job)
        return existing_job, False, None

    # 5. Brand new job record
    new_job = Job(
        title=clean_title,
        company=clean_company,
        category=clean_category,
        description=item.description,
        qualifications=item.qualifications,
        experience_requirements=item.experience_requirements,
        location=item.location or "India",
        country=item.country or "India",
        work_mode=clean_work_mode,
        employment_type=clean_emp_type,
        salary_range=item.salary_range,
        currency=item.currency,
        publication_date=parsed_pub_date,
        source_updated_date=parse_publication_date(item.source_updated_date),
        source_platform=item.source_platform,
        original_url=clean_orig_url,
        application_url=clean_app_url,
        application_status="Not reviewed",
        notes=item.notes or "",
        canonical_id=canon_id,
        verification_status=item.verification_status or "unverified",
        is_active=True,
        is_new=True,
        relevance_score=relevance.score if relevance else None,
        match_reason=relevance.reason[:255] if relevance else None
    )
    db.add(new_job)
    db.flush() # Populate new_job.id

    # Add source reference
    source_ref = JobSourceReference(
        job_id=new_job.id,
        source_name=item.source_platform,
        source_url=clean_orig_url,
        source_job_id=None
    )
    db.add(source_ref)

    db.commit()
    db.refresh(new_job)
    return new_job, True, None
