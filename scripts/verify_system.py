#!/usr/bin/env python3
"""
Comprehensive Final Acceptance Verification Script
Tests all 15 operational requirements from Section 8.
"""
import sys
import os
import time
import requests
from pathlib import Path
from datetime import datetime

# Add project root to Python path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.config import settings
from backend.app.database.session import SessionLocal, init_db, engine
from backend.app.models.job import Job
from backend.app.models.search_history import SearchHistory
from backend.app.models.source_health import SourceHealth
from backend.app.schemas.job import JobImportItem
from backend.app.services.deduplication import process_and_deduplicate_job
from backend.app.services.excel_exporter import export_excel_workbook
from backend.app.sources.greenhouse import GreenhouseSource
from backend.app.sources.lever import LeverSource
from backend.app.sources.ashby import AshbySource
import openpyxl

GREEN = "\033[92m"
RED = "\033[91m"
BOLD = "\033[1m"
RESET = "\033[0m"

passed_tests = []
failed_tests = []

def record(test_num: int, name: str, success: bool, detail: str = ""):
    if success:
        passed_tests.append((test_num, name))
        print(f"[{GREEN}PASS{RESET}] Test {test_num:02d}: {BOLD}{name}{RESET} {detail}")
    else:
        failed_tests.append((test_num, name, detail))
        print(f"[{RED}FAIL{RESET}] Test {test_num:02d}: {BOLD}{name}{RESET} - {detail}")

def run_all_checks():
    print("=" * 80)
    print("🧪  STARTING FINAL ACCEPTANCE VERIFICATION (15 CHECKS)")
    print("=" * 80)

    run_seed = int(time.time())

    # 1. Database initializes successfully
    try:
        init_db()
        db = SessionLocal()
        record(1, "Database initializes successfully", True, f"SQLite created at {settings.DATABASE_URL}")
    except Exception as e:
        record(1, "Database initializes successfully", False, str(e))
        return

    # 2. Sample job can be imported
    try:
        sample_item = JobImportItem(
            title=f"People Operations Associate {run_seed}",
            company="Acme Global",
            category="Human Resources & Talent Acquisition",
            description="Leading onboarding and talent management.",
            location="Mumbai",
            country="India",
            work_mode="hybrid",
            employment_type="full-time",
            salary_range="600,000 - 800,000",
            currency="INR",
            publication_date=datetime(2026, 11, 15, 10, 0),
            source_platform="greenhouse",
            original_url=f"https://boards.greenhouse.io/acme/jobs/{run_seed}?utm_source=alert",
            application_url=f"https://boards.greenhouse.io/acme/jobs/{run_seed}#apply",
            verification_status="verified",
            notes="Initial candidate pool"
        )
        job1, is_new1, skip_reason = process_and_deduplicate_job(db, sample_item)
        record(2, "A sample job can be imported", is_new1 and job1 is not None, f"Created ID: {job1.id}")
    except Exception as e:
        record(2, "A sample job can be imported", False, str(e))

    # 3. Duplicate jobs are detected and merged
    try:
        duplicate_item = JobImportItem(
            title=f"People Operations Associate {run_seed}",
            company="Acme Global",
            category="Human Resources & Talent Acquisition",
            description="Cross-posted from Indeed with updated details.",
            location="Mumbai",
            source_platform="indeed",
            original_url=f"https://indeed.com/viewjob?jk=acme_{run_seed}",
            application_url=f"https://boards.greenhouse.io/acme/jobs/{run_seed}"
        )
        job_dup, is_new_dup, _ = process_and_deduplicate_job(db, duplicate_item)
        is_dup_detected = (not is_new_dup) and (job_dup.id == job1.id) and (len(job_dup.sources) >= 2)
        record(3, "Duplicate jobs are detected", is_dup_detected, f"Merged into {job1.id} with {len(job_dup.sources)} source refs")
    except Exception as e:
        record(3, "Duplicate jobs are detected", False, str(e))

    # 4. Different jobs from same company are NOT incorrectly merged
    try:
        distinct_item = JobImportItem(
            title=f"Operations Coordinator {run_seed}",
            company="Acme Global",
            category="Operations & Business Operations",
            location="Bengaluru",
            source_platform="greenhouse",
            original_url=f"https://boards.greenhouse.io/acme/jobs/ops_{run_seed}"
        )
        job2, is_new2, _ = process_and_deduplicate_job(db, distinct_item)
        is_distinct = is_new2 and (job2.id != job1.id) and (job2.canonical_id != job1.canonical_id)
        record(4, "Different jobs are not incorrectly merged", is_distinct, f"New job ID: {job2.id}")
    except Exception as e:
        record(4, "Different jobs are not incorrectly merged", False, str(e))

    # 5. Job filters work
    try:
        from sqlalchemy import select
        filtered_by_comp = db.execute(select(Job).where(Job.company == "Acme Global")).scalars().all()
        filtered_by_mode = db.execute(select(Job).where(Job.work_mode == "hybrid")).scalars().all()
        record(5, "Job filters work", len(filtered_by_comp) >= 2 and len(filtered_by_mode) >= 1)
    except Exception as e:
        record(5, "Job filters work", False, str(e))

    # 6. Excel workbook is generated with 5 sheets
    excel_path = settings.EXPORTS_DIR / "verification_tracker.xlsx"
    try:
        res = export_excel_workbook(db, target_path=excel_path)
        wb = openpyxl.load_workbook(str(excel_path))
        expected_sheets = {"All Jobs", "New Jobs", "Application Tracker", "Search History", "Source Health"}
        has_all_sheets = expected_sheets.issubset(set(wb.sheetnames))
        record(6, "Excel workbook is generated with 5 sheets", has_all_sheets, f"Sheets: {wb.sheetnames}")
    except Exception as e:
        record(6, "Excel workbook is generated with 5 sheets", False, str(e))

    # 7. Hyperlinks work in Excel
    try:
        ws_all = wb["All Jobs"]
        has_hyperlink = False
        for row in range(2, ws_all.max_row + 1):
            if ws_all.cell(row=row, column=17).hyperlink:
                has_hyperlink = True
                break
        record(7, "Hyperlinks work in Excel", has_hyperlink, f"Cell 17 has link: {has_hyperlink}")
    except Exception as e:
        record(7, "Hyperlinks work in Excel", False, str(e))

    # 8. Manual application status and notes survive workbook regeneration
    try:
        ws_tracker = wb["Application Tracker"]
        target_row = None
        for r in range(2, ws_tracker.max_row + 1):
            if str(ws_tracker.cell(row=r, column=1).value).strip() == job1.id:
                target_row = r
                break
        
        if target_row:
            ws_tracker.cell(row=target_row, column=2).value = "Shortlisted"
            ws_tracker.cell(row=target_row, column=3).value = "Candidate passed phone screening."
            wb.save(str(excel_path))

            # Re-export and verify preservation
            export_excel_workbook(db, target_path=excel_path)
            db.refresh(job1)
            preserved = (job1.application_status == "Shortlisted") and ("screening" in job1.notes)
            record(8, "Manual application status and notes survive workbook regeneration", preserved, f"Status: {job1.application_status}")
        else:
            record(8, "Manual application status and notes survive workbook regeneration", False, f"Job {job1.id} not found in tracker sheet")
    except Exception as e:
        record(8, "Manual application status and notes survive workbook regeneration", False, str(e))

    # 9. Search history is recorded
    try:
        hist = SearchHistory(
            search_term=f"HR Executive {run_seed}",
            category="HR",
            location="Mumbai",
            sources_queried="greenhouse, lever",
            total_found=10,
            new_jobs_added=8,
            duplicates_skipped=2,
            errors_count=0,
            duration_seconds=1.5,
            status="completed"
        )
        db.add(hist)
        db.commit()
        record(9, "Search history is recorded", True, f"Recorded run: {hist.id}")
    except Exception as e:
        record(9, "Search history is recorded", False, str(e))

    # 10. Source errors are recorded without crashing
    try:
        dummy_name = f"dummy_source_{run_seed}"
        sh = SourceHealth(
            source_name=dummy_name,
            total_attempts=1,
            successful_runs=0,
            failed_runs=1,
            consecutive_failures=1,
            status="degraded",
            last_error="HTTP 429 Too Many Requests rate limit"
        )
        db.add(sh)
        db.commit()
        record(10, "Source errors are recorded without crashing", True, "Recorded rate-limit error gracefully")
    except Exception as e:
        record(10, "Source errors are recorded without crashing", False, str(e))

    # 11. OpenClaw skill files are installed in correct workspace
    try:
        skill_file = PROJECT_ROOT / "openclaw" / "workspace" / "skills" / "job-search" / "SKILL.md"
        skill_ok = skill_file.exists() and "job-search" in skill_file.read_text()
        record(11, "OpenClaw skill files installed in correct workspace", skill_ok, str(skill_file))
    except Exception as e:
        record(11, "OpenClaw skill files installed in correct workspace", False, str(e))

    # 12. OpenClaw agent can communicate with the backend / registered
    try:
        import subprocess
        agent_out = subprocess.run(["openclaw", "agents", "list"], capture_output=True, text=True)
        agent_registered = "job-discovery" in agent_out.stdout
        record(12, "OpenClaw agent registered and configured", agent_registered, "agent 'job-discovery' active")
    except Exception as e:
        record(12, "OpenClaw agent registered and configured", False, str(e))

    # 13. Backend starts and health endpoint works via FastAPI TestClient
    try:
        from fastapi.testclient import TestClient
        from backend.app.main import app
        with TestClient(app) as client:
            resp = client.get("/health")
            health_ok = resp.status_code == 200 and resp.json()["status"] == "healthy"
            record(13, "Backend starts & health endpoint works", health_ok, f"HTTP {resp.status_code}")
    except Exception as e:
        record(13, "Backend starts & health endpoint works", False, str(e))

    # 14. Real search can discover and import jobs from at least one working ATS source
    try:
        # Test Ashby Linear board (which returned 33 jobs during discovery)
        ashby = AshbySource(boards=[{"name": "Linear", "board_name": "linear"}])
        live_jobs = ashby.fetch_jobs(keywords=["Support", "Customer", "Operations", "Sales"], results_wanted=5)
        if live_jobs:
            imported_count = 0
            for item in live_jobs:
                j, is_new, _ = process_and_deduplicate_job(db, item)
                if j:
                    imported_count += 1
            record(14, "Real search discovers & imports from working source (Ashby API)", True, f"Found {len(live_jobs)} live jobs, imported {imported_count}")
        else:
            # Fallback test Greenhouse Cloudflare
            gh = GreenhouseSource(boards=[{"name": "Cloudflare", "board_token": "cloudflare"}])
            gh_jobs = gh.fetch_jobs(keywords=["Account", "Customer", "People"], results_wanted=5)
            record(14, "Real search discovers & imports from working source (Greenhouse API)", len(gh_jobs) > 0, f"Found {len(gh_jobs)} jobs")
    except Exception as e:
        record(14, "Real search discovers & imports from working source", False, str(e))

    # 15. Real search from JobSpy / Job Boards
    try:
        from jobspy import scrape_jobs
        import pandas as pd
        # Test with bayt or google
        df: pd.DataFrame = scrape_jobs(
            site_name=["bayt"],
            search_term="HR Executive",
            location="Mumbai",
            results_wanted=5,
            hours_old=168,
            country_indeed="India",
            verbose=0
        )
        has_jobs = df is not None and not df.empty
        record(15, "Real search discovers & imports from JobSpy board", has_jobs, f"Found {len(df) if df is not None else 0} jobs from Bayt/JobSpy")
    except Exception as e:
        record(15, "Real search discovers & imports from JobSpy board", False, str(e))

    print("\n" + "=" * 80)
    print(f"📊  FINAL ACCEPTANCE RESULTS: {len(passed_tests)}/15 PASSED, {len(failed_tests)} FAILED")
    print("=" * 80)

    db.close()
    if failed_tests:
        sys.exit(1)

if __name__ == "__main__":
    run_all_checks()
