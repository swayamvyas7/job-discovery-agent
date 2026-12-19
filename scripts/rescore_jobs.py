#!/usr/bin/env python3
"""
Score the jobs already in the database against a search, and optionally hide
the irrelevant ones.

Jobs stored before the relevance gate existed have no score. This shows what
would be kept/rejected for the roles you actually want.

Default is a DRY RUN: no job data is written (the DB just gets the two new
relevance columns, as any search run does). With --apply:
  * every job gets its relevance_score / match_reason updated, and
  * rejected jobs are set to application status "Not relevant" - but ONLY if
    they are still "Not reviewed" and have no notes. Anything you have touched
    is never changed. Nothing is deleted. Undo by changing the status back.

Usage:
    .venv/bin/python scripts/rescore_jobs.py -k "Customer Service, Operations Associate" -l "Pune, Mumbai"
    .venv/bin/python scripts/rescore_jobs.py -k "Customer Service" -l "Pune" --apply
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import select

from backend.app.database.session import SessionLocal, init_db
from backend.app.models.job import Job
from backend.app.schemas.job import JobImportItem
from backend.app.services.excel_exporter import export_excel_workbook
from backend.app.services.relevance import build_criteria, score_job
from backend.app.services.search_service import load_search_profile
from backend.app.utils.synonyms import expand_search_keywords

UNTOUCHED_STATUS = "Not reviewed"
HIDDEN_STATUS = "Not relevant"


def _split(value):
    return [v.strip() for v in value.split(",") if v.strip()] if value else []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keyword", "-k", required=True, help="Role(s) you want, comma-separated.")
    parser.add_argument("--location", "-l", default="", help="Location(s) you want, comma-separated.")
    parser.add_argument("--profile", "-p", default=None)
    parser.add_argument("--min-score", type=float, default=None, dest="min_score")
    parser.add_argument("--apply", action="store_true", help="Write scores and hide rejected untouched jobs.")
    parser.add_argument("--show", type=int, default=20, help="Rows to print for each of kept/rejected.")
    args = parser.parse_args()

    keywords = []
    for kw in _split(args.keyword):
        keywords.extend(expand_search_keywords(kw))
    criteria = build_criteria(load_search_profile(args.profile), keywords, _split(args.location),
                              min_score=args.min_score)

    init_db()
    db = SessionLocal()
    try:
        jobs = db.execute(select(Job)).scalars().all()
        kept, rejected, hidden, protected = [], [], 0, 0
        reasons = Counter()
        for job in jobs:
            item = JobImportItem(
                title=job.title, company=job.company, description=job.description,
                experience_requirements=job.experience_requirements, location=job.location,
                work_mode=job.work_mode, source_platform=job.source_platform, original_url=job.original_url,
            )
            result = score_job(item, criteria)
            (kept if result.accepted else rejected).append((result, job))
            if not result.accepted:
                reasons[result.reason.split(":")[0].split("(")[0].split("'")[0].strip()] += 1
            if args.apply:
                job.relevance_score = result.score
                job.match_reason = result.reason[:255]
                if not result.accepted:
                    if job.application_status == UNTOUCHED_STATUS and not (job.notes or "").strip():
                        job.application_status = HIDDEN_STATUS
                        hidden += 1
                    else:
                        protected += 1

        kept.sort(key=lambda r: r[0].score, reverse=True)
        print(f"\nKEPT {len(kept)} / {len(jobs)} (top {min(args.show, len(kept))})")
        for r, j in kept[:args.show]:
            print(f"  {r.score:.2f} | {j.title} @ {j.company} | {j.location} | {r.reason}")
        print(f"\nREJECTED {len(rejected)} (first {min(args.show, len(rejected))})")
        for r, j in rejected[:args.show]:
            print(f"  {j.title} @ {j.company} | {j.location} | {r.reason}")
        print("\nRejection reasons: " + ", ".join(f"{k} {v}" for k, v in reasons.most_common(8)))

        if args.apply:
            db.commit()
            export_excel_workbook(db)
            print(f"\nApplied: scores saved; {hidden} untouched jobs set to '{HIDDEN_STATUS}'; "
                  f"{protected} rejected jobs left alone because you already reviewed/annotated them.")
        else:
            print("\nDry run - nothing written. Re-run with --apply to save scores and hide rejected jobs.")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
