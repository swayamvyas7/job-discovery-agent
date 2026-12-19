#!/usr/bin/env python3
"""
Import jobs discovered by an LLM agent (Claude Code, OpenClaw, ...) straight into
the local database - no backend server needed.

Every job passes the same relevance gate and deduplication as scraped results,
so an agent cannot add off-target vacancies. Reads JSON from --file or stdin:

    {"jobs": [{"title": "...", "company": "...", "location": "Pune",
               "source_platform": "company_site", "original_url": "https://...",
               "verification_status": "verified", ...}]}

(a bare JSON list of jobs is accepted too). Field reference: JobImportItem in
backend/app/schemas/job.py.

Usage:
    .venv/bin/python scripts/import_jobs.py --keyword "Customer Service" --location "Pune" --file found.json
    .venv/bin/python scripts/import_jobs.py -k "HR Executive" -l "Mumbai" <<'JSON'
    {"jobs": [...]}
    JSON
"""
import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from pydantic import ValidationError

from backend.app.database.session import SessionLocal, init_db
from backend.app.schemas.job import JobImportItem
from backend.app.services.deduplication import process_and_deduplicate_job
from backend.app.services.excel_exporter import export_excel_workbook
from backend.app.services.relevance import build_criteria, score_job
from backend.app.services.search_service import load_search_profile


def _split(value):
    return [v.strip() for v in value.split(",") if v.strip()] if value else []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keyword", "-k", required=True, help="Role(s) that were searched, comma-separated.")
    parser.add_argument("--location", "-l", default="", help="Location(s) that were searched, comma-separated.")
    parser.add_argument("--file", "-f", help="JSON file to read (default: stdin).")
    parser.add_argument("--profile", "-p", default=None, help="Search profile id (default: active profile).")
    parser.add_argument("--min-score", type=float, default=None, dest="min_score")
    parser.add_argument("--no-export", action="store_true", help="Skip refreshing the Excel workbook.")
    args = parser.parse_args()

    raw = Path(args.file).read_text(encoding="utf-8") if args.file else sys.stdin.read()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON: {e}")
        return 2
    records = data.get("jobs", []) if isinstance(data, dict) else data
    if not isinstance(records, list):
        print("❌ Expected {\"jobs\": [...]} or a JSON list of jobs.")
        return 2

    criteria = build_criteria(
        load_search_profile(args.profile), _split(args.keyword), _split(args.location),
        min_score=args.min_score,
    )

    init_db()
    db = SessionLocal()
    added = merged = rejected = invalid = 0
    try:
        for idx, record in enumerate(records):
            try:
                item = JobImportItem.model_validate(record)
            except ValidationError as e:
                invalid += 1
                print(f"  ✗ #{idx} invalid: {e.errors()[0].get('loc')} {e.errors()[0].get('msg')}")
                continue
            result = score_job(item, criteria)
            if not result.accepted:
                rejected += 1
                print(f"  – rejected  {item.title} @ {item.company}: {result.reason}")
                continue
            job, is_new, skip = process_and_deduplicate_job(db, item, relevance=result)
            if skip:
                rejected += 1
                print(f"  – rejected  {item.title} @ {item.company}: {skip}")
            elif is_new:
                added += 1
                print(f"  ✓ added     {result.score:.2f} {job.title} @ {job.company} ({job.id})")
            else:
                merged += 1
                print(f"  = duplicate {job.title} @ {job.company} ({job.id})")
        if not args.no_export and added:
            export_excel_workbook(db)
    finally:
        db.close()

    print(f"\nSummary: {added} added, {merged} duplicates merged, {rejected} rejected, {invalid} invalid")
    return 0 if invalid == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
