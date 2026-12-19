from datetime import datetime
from backend.app.models.job import Job, JobSourceReference
from backend.app.models.search_history import SearchHistory
from backend.app.models.source_health import SourceHealth

def test_job_model_23_fields(db):
    job = Job(
        id="job_test123",
        title="Talent Acquisition Coordinator",
        company="Global Enterprise",
        category="Human Resources & Talent Acquisition",
        description="Coordinates interviews and onboarding.",
        qualifications="Bachelor's degree in HR or Business",
        experience_requirements="1-3 years",
        location="Bengaluru",
        country="India",
        work_mode="hybrid",
        employment_type="full-time",
        salary_range="500,000 - 700,000",
        currency="INR",
        publication_date=datetime(2026, 11, 10, 10, 0, 0),
        source_updated_date=datetime(2026, 11, 12, 12, 0, 0),
        first_discovered_at=datetime.utcnow(),
        last_verified_at=datetime.utcnow(),
        source_platform="greenhouse",
        original_url="https://boards.greenhouse.io/global/jobs/123",
        application_url="https://boards.greenhouse.io/global/jobs/123#app",
        application_status="Not reviewed",
        notes="Candidate looks suitable.",
        canonical_id="can_test_hash_123",
        verification_status="verified",
        is_active=True,
        is_new=True
    )
    db.add(job)
    db.commit()

    saved = db.get(Job, "job_test123")
    assert saved is not None
    assert saved.title == "Talent Acquisition Coordinator"
    assert saved.company == "Global Enterprise"
    assert saved.work_mode == "hybrid"
    assert saved.salary_range == "500,000 - 700,000"
    assert saved.currency == "INR"
    assert saved.publication_date == datetime(2026, 11, 10, 10, 0, 0)
    assert saved.canonical_id == "can_test_hash_123"

def test_search_history_and_source_health(db):
    hist = SearchHistory(
        search_term="HR Executive",
        category="HR",
        location="Mumbai",
        sources_queried="greenhouse, lever, linkedin",
        total_found=45,
        new_jobs_added=30,
        duplicates_skipped=15,
        errors_count=0,
        duration_seconds=4.2,
        status="completed"
    )
    db.add(hist)

    health = SourceHealth(
        source_name="greenhouse",
        total_attempts=5,
        successful_runs=5,
        failed_runs=0,
        consecutive_failures=0,
        status="healthy"
    )
    db.add(health)
    db.commit()

    saved_hist = db.get(SearchHistory, hist.id)
    assert saved_hist.total_found == 45
    assert saved_hist.new_jobs_added == 30

    saved_health = db.get(SourceHealth, "greenhouse")
    assert saved_health.status == "healthy"
    assert saved_health.successful_runs == 5
