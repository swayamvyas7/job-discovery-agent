#!/usr/bin/env python3
"""
CLI Runner to trigger immediate job discovery search and update Excel workbook.

Usage examples:
    ./.venv/bin/python scripts/run_search.py
    ./.venv/bin/python scripts/run_search.py --keyword "Customer Service" --location "Pune"
    ./.venv/bin/python scripts/run_search.py --keyword "Customer Service, HR Executive" --location "Pune, Mumbai"
    ./.venv/bin/python scripts/run_search.py --keyword "HR Executive" --location "Mumbai" --hours-old 24
    ./.venv/bin/python scripts/run_search.py --keyword "Operations Associate, Business Development" --location "Bengaluru, Remote" --hours-old 48 --limit 50
    ./.venv/bin/python scripts/run_search.py --keyword "Sales Executive" --location "Delhi NCR" --hours-old 72 --sources linkedin,naukri,indeed
    ./.venv/bin/python scripts/run_search.py --work-mode remote --hours-old 24 --limit 30

Hours old reference:
    24   = jobs posted in the last 24 hours (today)
    48   = last 2 days
    72   = last 3 days
    168  = last 7 days (default)
    336  = last 2 weeks
    720  = last 30 days
"""
import sys
import argparse
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.config import settings
from backend.app.database.session import SessionLocal, init_db
from backend.app.schemas.search import SearchStartRequest
from backend.app.services.search_service import execute_job_search
from backend.app.utils.logger import logger
from backend.app.models.job import Job

VALID_WORK_MODES = {"onsite", "hybrid", "remote", "any"}
VALID_SOURCES = {
    "linkedin", "indeed", "naukri", "glassdoor", "google",
    "bayt", "greenhouse", "lever", "ashby"
}

def main():
    parser = argparse.ArgumentParser(
        description="Job Discovery Search CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    parser.add_argument(
        "--keyword", "-k",
        type=str,
        help="Search keyword(s), single or comma-separated. Example: 'Customer Service' or 'Customer Service, HR Executive, Operations'."
    )
    parser.add_argument(
        "--location", "-l",
        type=str,
        help="City or region(s), single or comma-separated. Examples: 'Pune' or 'Pune, Mumbai, Bengaluru, Remote'."
    )
    parser.add_argument(
        "--hours-old", "-H",
        type=int,
        default=168,
        dest="hours_old",
        help=(
            "Only return jobs posted within this many hours. "
            "24=today, 48=2 days, 72=3 days, 168=7 days (default), 336=2 weeks, 720=30 days."
        )
    )
    parser.add_argument(
        "--limit", "-n",
        type=int,
        default=25,
        help="Results requested from each board per keyword per location (min 10, max 50); "
             "irrelevant ones are then filtered out. Default: 25."
    )
    parser.add_argument(
        "--sources", "-s",
        type=str,
        default=None,
        help=(
            "Comma-separated list of sources to query. "
            "Options: linkedin, indeed, naukri, glassdoor, google, bayt, greenhouse, lever, ashby. "
            "Example: --sources linkedin,naukri,indeed"
        )
    )
    parser.add_argument(
        "--work-mode", "-w",
        type=str,
        default=None,
        dest="work_mode",
        choices=["onsite", "hybrid", "remote", "any"],
        help="'remote' keeps only remote jobs; onsite/hybrid/any do not filter (default: any)."
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=None,
        dest="min_score",
        help="Minimum relevance (0-1) a job needs to be saved. Default: profile min_relevance_score (0.6). "
             "Lower = more results but noisier; 0.9 = near-exact title matches only."
    )
    parser.add_argument(
        "--top",
        type=int,
        default=15,
        help="How many of the best new matches to print after the search. Default: 15."
    )
    parser.add_argument(
        "--profile", "-p",
        type=str,
        default="india_non_technical_mid_entry",
        help="Search profile ID from config/search_profiles.json. Default: 'india_non_technical_mid_entry'."
    )
    parser.add_argument(
        "--list-profiles",
        action="store_true",
        help="List all available search profile IDs from config/search_profiles.json and exit."
    )

    args = parser.parse_args()

    # Handle --list-profiles
    if args.list_profiles:
        import json
        profile_file = settings.CONFIG_DIR / "search_profiles.json"
        if profile_file.exists():
            data = json.loads(profile_file.read_text())
            profiles = data.get("profiles", {})
            active = data.get("active_profile", "")
            print("\nAvailable Search Profiles:")
            for pid, pdata in profiles.items():
                marker = " ◀ ACTIVE" if pid == active else ""
                print(f"  {pid}{marker}")
                print(f"    Name: {pdata.get('name', 'N/A')}")
                print(f"    Categories: {len(pdata.get('categories', []))}")
                print()
        else:
            print("No config/search_profiles.json found.")
        return

    # Validate hours-old
    if args.hours_old < 1:
        print("❌ --hours-old must be at least 1.")
        sys.exit(1)
    if args.hours_old > 8760:
        print("⚠️  --hours-old is very large (>365 days). Most job boards don't index listings that old.")
    if args.min_score is not None and not 0.0 <= args.min_score <= 1.0:
        print("❌ --min-score must be between 0 and 1.")
        sys.exit(1)

    # Parse sources
    sources_list = None
    if args.sources:
        raw_sources = [s.strip().lower() for s in args.sources.split(",") if s.strip()]
        invalid = [s for s in raw_sources if s not in VALID_SOURCES]
        if invalid:
            print(f"❌ Unknown source(s): {invalid}")
            print(f"   Valid options: {', '.join(sorted(VALID_SOURCES))}")
            sys.exit(1)
        sources_list = raw_sources

    init_db()
    db = SessionLocal()

    keywords = [k.strip() for k in args.keyword.split(",") if k.strip()] if args.keyword else None
    locations = [l.strip() for l in args.location.split(",") if l.strip()] if args.location else None

    req = SearchStartRequest(
        profile_id=args.profile,
        keywords=keywords,
        locations=locations,
        results_wanted=args.limit,
        hours_old=args.hours_old,
        sources=sources_list,
        work_mode=args.work_mode if args.work_mode != "any" else None,
        min_relevance_score=args.min_score
    )

    kw_display = ", ".join(keywords) if keywords else "(from profile)"
    loc_display = ", ".join(locations) if locations else "(from profile)"

    # Pretty-print startup summary
    print("=" * 70)
    print("🚀  JOB DISCOVERY AGENT - STARTING VACANCY SEARCH")
    print(f"   Profile:    {args.profile}")
    print(f"   Keywords:   {kw_display}")
    print(f"   Locations:  {loc_display}")
    print(f"   Hours old:  ≤{args.hours_old}h  ({_hours_label(args.hours_old)})")
    print(f"   Limit:      {args.limit} per source")
    print(f"   Sources:    {', '.join(sources_list) if sources_list else '(from profile)'}")
    print(f"   Work mode:  {args.work_mode or 'any'}")
    print("=" * 70)

    try:
        started_at = datetime.utcnow()
        res = execute_job_search(db, req)
        print("\n" + "=" * 70)
        print("✅  SEARCH COMPLETE")
        print(f"   Status:             {res.status.upper()}")
        print(f"   Total Discovered:   {res.total_found}")
        print(f"   New Jobs Added:     {res.new_jobs_added}")
        print(f"   Duplicates Merged:  {res.duplicates_skipped}")
        print(f"   Filtered (irrelevant): {res.filtered_irrelevant}")
        print(f"   Errors Logged:      {res.errors_count}")
        print(f"   Duration:           {res.duration_seconds}s")
        print(f"   Excel Workbook:     {settings.EXCEL_EXPORT_PATH.resolve()}")
        print("=" * 70)
        _print_top_matches(db, started_at, args.top)
        if res.new_jobs_added > 0:
            print(f"\n💡 Open your tracker: open exports/job_tracker.xlsx")
        if res.errors_count > 0:
            print(f"\n⚠️  {res.errors_count} source error(s) logged — check: curl http://127.0.0.1:8000/api/sources/health")
    except Exception as e:
        print(f"\n❌ Search failed with error: {e}")
        logger.exception("Search command failed")
        sys.exit(1)
    finally:
        db.close()

def _print_top_matches(db, since, limit: int) -> None:
    """Prints the best-scoring jobs first discovered during this run."""
    if limit <= 0:
        return
    jobs = db.execute(
        select(Job)
        .where(Job.first_discovered_at >= since)
        .order_by(Job.relevance_score.desc().nulls_last(), Job.first_discovered_at.desc())
        .limit(limit)
    ).scalars().all()
    if not jobs:
        return
    print(f"\n🎯 Top {len(jobs)} new matches (relevance | title @ company | location | link)")
    for j in jobs:
        score = f"{j.relevance_score:.2f}" if j.relevance_score is not None else " -- "
        print(f"  {score} | {j.title} @ {j.company} | {j.location} | {j.application_url or j.original_url}")
        if j.match_reason:
            print(f"         ↳ {j.match_reason}")


def _hours_label(hours: int) -> str:
    """Returns a human-readable label for the hours_old value."""
    if hours <= 24:
        return "today only"
    elif hours <= 48:
        return "last 2 days"
    elif hours <= 72:
        return "last 3 days"
    elif hours <= 168:
        return "last 7 days"
    elif hours <= 336:
        return "last 2 weeks"
    elif hours <= 720:
        return "last 30 days"
    else:
        days = hours // 24
        return f"last {days} days"

if __name__ == "__main__":
    main()
