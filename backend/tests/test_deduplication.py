import pytest
from backend.app.schemas.job import JobImportItem
from backend.app.services.deduplication import process_and_deduplicate_job, generate_canonical_id
from backend.app.utils.url_helper import canonicalize_url
from backend.app.utils.synonyms import is_technical_job

def test_canonicalize_url():
    raw_url = "https://www.linkedin.com/jobs/view/123456/?utm_source=feed&utm_medium=email&ref=share#apply"
    clean = canonicalize_url(raw_url)
    assert "utm_source" not in clean
    assert "utm_medium" not in clean
    assert "ref" not in clean
    assert "#apply" not in clean
    assert clean == "https://www.linkedin.com/jobs/view/123456"

def test_technical_role_filtering():
    is_tech, pattern = is_technical_job("Senior Full Stack Developer", "Building React and Node applications")
    assert is_tech is True
    assert pattern is not None

    is_tech, pattern = is_technical_job("Human Resources Executive", "Managing employee payroll, onboarding, and recruitment")
    assert is_tech is False
    assert pattern is None

    is_tech, pattern = is_technical_job("Operations Associate", "Handling client escalations and supply chain logistics")
    assert is_tech is False
    assert pattern is None

def test_deduplication_exact_match(db):
    job1 = JobImportItem(
        title="HR Operations Specialist",
        company="Acme Corp",
        category="Human Resources & Talent Acquisition",
        description="Great HR opportunity",
        location="Mumbai",
        source_platform="linkedin",
        original_url="https://linkedin.com/jobs/view/100?utm_source=alert"
    )

    rec1, is_new1, skip1 = process_and_deduplicate_job(db, job1)
    assert is_new1 is True
    assert skip1 is None
    assert rec1.title == "Hr Operations Specialist"

    # Second import from different source (e.g. Indeed) with same role & company
    job2 = JobImportItem(
        title="HR Operations Specialist",
        company="Acme Corp",
        category="Human Resources & Talent Acquisition",
        description="Enriched description from Indeed",
        location="Mumbai",
        source_platform="indeed",
        original_url="https://indeed.com/viewjob?jk=200"
    )

    rec2, is_new2, skip2 = process_and_deduplicate_job(db, job2)
    assert is_new2 is False # Identified as duplicate
    assert rec2.id == rec1.id
    # Multi-source reference should be added
    assert len(rec2.sources) == 2
    sources_recorded = {s.source_name for s in rec2.sources}
    assert "linkedin" in sources_recorded
    assert "indeed" in sources_recorded

def test_different_vacancies_not_merged(db):
    job_hr = JobImportItem(
        title="HR Associate",
        company="Tata Services",
        location="Mumbai",
        source_platform="naukri",
        original_url="https://naukri.com/job/1"
    )

    job_ops = JobImportItem(
        title="Operations Coordinator",
        company="Tata Services",
        location="Mumbai",
        source_platform="naukri",
        original_url="https://naukri.com/job/2"
    )

    rec1, is_new1, _ = process_and_deduplicate_job(db, job_hr)
    rec2, is_new2, _ = process_and_deduplicate_job(db, job_ops)

    assert is_new1 is True
    assert is_new2 is True
    assert rec1.id != rec2.id
    assert rec1.canonical_id != rec2.canonical_id
