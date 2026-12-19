import json
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from backend.app.schemas.search import SearchStartRequest, SearchStartResponse
from backend.app.models.search_history import SearchHistory
from backend.app.sources.greenhouse import GreenhouseSource
from backend.app.sources.lever import LeverSource
from backend.app.sources.ashby import AshbySource
from backend.app.sources.jobspy_source import JobSpySource
from backend.app.services.deduplication import process_and_deduplicate_job
from backend.app.services.excel_exporter import export_excel_workbook
from backend.app.services.relevance import build_criteria, score_job
from backend.app.schemas.job import JobImportItem
from backend.app.config import settings
from backend.app.utils.synonyms import expand_search_keywords
from backend.app.utils.logger import logger

def load_search_profile(profile_id: Optional[str] = None) -> Dict[str, Any]:
    """Loads search profile from config/search_profiles.json."""
    config_file = settings.CONFIG_DIR / "search_profiles.json"
    if not config_file.exists():
        return {}

    try:
        with open(config_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            profiles = data.get("profiles", {})
            active_id = profile_id or data.get("active_profile", "india_non_technical_mid_entry")
            return profiles.get(active_id, {})
    except Exception as e:
        logger.warning(f"Failed to load search profile: {e}")
        return {}


MAX_PROFILE_KEYWORDS = 5


def _unique(values: List[str]) -> List[str]:
    seen = set()
    out = []
    for v in values:
        if v and v.lower() not in seen:
            seen.add(v.lower())
            out.append(v)
    return out


def _round_robin_profile_keywords(profile: Dict[str, Any], limit: int) -> List[str]:
    """Picks keywords alternating across categories: 1st of each, then 2nd of each, ..."""
    columns = [cat.get("keywords", []) for cat in profile.get("categories", [])]
    picked: List[str] = []
    depth = 0
    while len(picked) < limit and any(depth < len(c) for c in columns):
        for col in columns:
            if depth < len(col) and len(picked) < limit:
                picked.append(col[depth])
        depth += 1
    return picked


def _reason_bucket(reason: str) -> str:
    """Groups rejection reasons for the run summary log."""
    for prefix in ("low relevance", "technical role", "excluded keyword", "excluded company",
                   "too senior", "needs", "outside India", "location", "not remote", "only remote"):
        if reason.startswith(prefix):
            return "experience" if prefix == "needs" else prefix
    return "other"


def execute_job_search(
    db: Session,
    request: SearchStartRequest
) -> SearchStartResponse:
    """
    Coordinates multi-source job discovery across ATS platforms and job boards,
    deduplicates vacancies, logs search history, updates source health, and refreshes Excel.
    """
    start_time = time.time()
    profile = load_search_profile(request.profile_id)

    # Resolve keywords. Profile runs take keywords round-robin across categories
    # so every category is searched, not just the first one.
    keywords = request.keywords
    profile_terms: List[str] = []
    if not keywords:
        keywords = _round_robin_profile_keywords(profile, MAX_PROFILE_KEYWORDS)
        for cat in profile.get("categories", []):
            profile_terms.extend(cat.get("keywords", []) + cat.get("synonyms", []))
    if not keywords:
        keywords = ["HR Executive", "Operations Associate", "Business Development Associate"]

    # Expand keywords with related non-technical variations
    expanded_keywords = []
    for kw in keywords[:MAX_PROFILE_KEYWORDS]:
        expanded_keywords.extend(expand_search_keywords(kw))
    final_keywords = _unique(expanded_keywords)

    # Resolve locations
    locations = request.locations or profile.get("locations", ["Mumbai", "Bengaluru", "Remote"])
    # Resolve sources
    sources_to_query = request.sources or profile.get("sources", ["greenhouse", "lever", "ashby", "bayt", "naukri", "google"])
    results_wanted = request.results_wanted or profile.get("max_results_per_category", 25)
    hours_old = request.hours_old or profile.get("hours_old", 168)

    # Every result from every source must pass the relevance gate before storage.
    criteria = build_criteria(
        profile,
        keywords=_unique(final_keywords + profile_terms),
        locations=locations,
        work_mode=request.work_mode,
        min_score=request.min_relevance_score,
    )
    rejection_reasons: Counter = Counter()

    total_found = 0
    new_jobs_added = 0
    duplicates_skipped = 0
    filtered_irrelevant = 0
    errors_count = 0
    errors_list: List[str] = []

    def ingest(items: List[JobImportItem]) -> None:
        nonlocal total_found, new_jobs_added, duplicates_skipped, filtered_irrelevant
        for item in items:
            total_found += 1
            result = score_job(item, criteria)
            if not result.accepted:
                filtered_irrelevant += 1
                rejection_reasons[_reason_bucket(result.reason)] += 1
                logger.debug(f"Rejected '{item.title}' @ {item.company} ({item.location}): {result.reason}")
                continue
            job, is_new, skip_reason = process_and_deduplicate_job(db, item, relevance=result)
            if skip_reason:
                filtered_irrelevant += 1
                continue
            if is_new:
                new_jobs_added += 1
            else:
                duplicates_skipped += 1

    logger.info(f"Starting job discovery for {len(final_keywords)} keyword variations in {locations} across {sources_to_query}")

    # 1. Official ATS Sources
    ats_sources = []
    if "greenhouse" in sources_to_query:
        ats_sources.append(GreenhouseSource())
    if "lever" in sources_to_query:
        ats_sources.append(LeverSource())
    if "ashby" in sources_to_query:
        ats_sources.append(AshbySource())

    for ats in ats_sources:
        try:
            items = ats.fetch_jobs(
                keywords=final_keywords,
                locations=locations,
                results_wanted=results_wanted,
                hours_old=hours_old
            )
            ats.record_attempt(db, success=True)
            ingest(items)
        except Exception as e:
            errors_count += 1
            err_msg = f"{ats.source_name} failure: {str(e)}"
            errors_list.append(err_msg)
            ats.record_attempt(db, success=False, error_message=str(e))
            logger.error(err_msg)

    # 2. JobSpy Job Board Sources
    jobspy_sites = [s for s in sources_to_query if s in ["indeed", "linkedin", "glassdoor", "google", "naukri", "bayt", "zip_recruiter"]]
    if jobspy_sites:
        jobspy_source = JobSpySource(sites=jobspy_sites, country="India")
        # When user provides explicit keywords/locations, search all of them (up to 8 to avoid rate limits)
        # Board searches are fuzzy, so use the un-expanded, category-balanced keywords.
        target_jobspy_kws = request.keywords[:8] if request.keywords else keywords[:4]
        target_jobspy_locs = request.locations[:5] if request.locations else locations[:3]
        try:
            items = jobspy_source.fetch_jobs(
                keywords=target_jobspy_kws,
                locations=target_jobspy_locs,
                results_wanted=results_wanted,
                hours_old=hours_old
            )
            jobspy_source.record_attempt(db, success=True)
            ingest(items)
        except Exception as e:
            errors_count += 1
            err_msg = f"JobSpy source failure: {str(e)}"
            errors_list.append(err_msg)
            jobspy_source.record_attempt(db, success=False, error_message=str(e))
            logger.error(err_msg)

    duration = time.time() - start_time
    if filtered_irrelevant:
        breakdown = ", ".join(f"{k}: {v}" for k, v in rejection_reasons.most_common())
        logger.info(f"Relevance gate rejected {filtered_irrelevant}/{total_found} results ({breakdown})")

    # 3. Record Search History
    status = "completed" if errors_count == 0 else ("partial" if new_jobs_added > 0 else "failed")
    history = SearchHistory(
        search_term=", ".join(final_keywords[:3]),
        category=profile.get("name", "Non-Technical"),
        location=", ".join(locations[:3]),
        sources_queried=", ".join(sources_to_query),
        total_found=total_found,
        new_jobs_added=new_jobs_added,
        duplicates_skipped=duplicates_skipped,
        errors_count=errors_count,
        duration_seconds=round(duration, 2),
        status=status,
        error_summary="; ".join(errors_list) if errors_list else None
    )
    db.add(history)
    db.commit()

    # 4. Refresh Excel workbook
    try:
        export_excel_workbook(db)
    except Exception as e:
        logger.error(f"Failed to auto-export Excel after search: {e}")

    return SearchStartResponse(
        search_id=history.id,
        status=status,
        message=(
            f"Search completed in {duration:.1f}s: {new_jobs_added} new jobs added, "
            f"{duplicates_skipped} duplicates merged, {filtered_irrelevant} irrelevant results filtered."
        ),
        total_found=total_found,
        new_jobs_added=new_jobs_added,
        duplicates_skipped=duplicates_skipped,
        filtered_irrelevant=filtered_irrelevant,
        errors_count=errors_count,
        duration_seconds=round(duration, 2)
    )
