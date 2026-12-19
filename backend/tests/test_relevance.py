"""
Relevance gate tests. Titles/locations are real examples that the old pipeline
stored for "Customer Service / Operations Associate in Pune, Mumbai, Hyderabad"
and "HR Executive in Mumbai" searches.
"""
import pytest
from sqlalchemy import create_engine, inspect, text

from backend.app.schemas.job import JobImportItem
from backend.app.schemas.search import SearchStartRequest
from backend.app.services import search_service
from backend.app.services.relevance import (
    RelevanceCriteria, build_criteria, parse_min_experience_years, score_job,
)
from backend.app.utils.synonyms import expand_search_keywords


def job(title, location="Pune, Maharashtra, India", **kw):
    return JobImportItem(title=title, company=kw.pop("company", "Acme"), location=location,
                         source_platform="linkedin", original_url=kw.pop("url", f"https://x/{title}"), **kw)


CS = RelevanceCriteria(
    keywords=["Customer Service", "Operations Associate"],
    locations=["Pune", "Mumbai", "Hyderabad"],
    max_experience_years=5,
)


@pytest.mark.parametrize("title", [
    "Customer Service Representative",
    "Jr Customer Service Executive - Global Customer Service Operations",
    "Representative Customer Service",
    "Csr - Fresher & Experienced Client Service Representative - Us Shift",
    "Customer Support Executive",
    "Hiring For Voice/Chat/Email",
    "Associate - Operations",
    "Securities Operations Associate Ii",
    "Godrej - Real Estate | inbound Voice & Email Process | Sal upto 33K",
    "CSA",
])
def test_relevant_titles_are_kept(title):
    assert score_job(job(title), CS).accepted


@pytest.mark.parametrize("title, reason_start", [
    ("Scrum Master - Technical Delivery Lead", "technical role"),
    ("Sap Bw4 Hana Consultant", "technical role"),
    ("Senior Service Cloud Developer", "technical role"),
    ("Customer Success Engineer", "technical role"),
    ("Director Strategy And Chief Of Staff", "too senior"),
    ("Head Of Sales", "too senior"),
    ("Senior Product Manager I", "low relevance"),
    ("Production Agent L1", "low relevance"),
    ("Sr Relationship Manager - Affluent Relations", "low relevance"),
    ("Customer Success Manager", "low relevance"),  # adjacent function, and a manager
])
def test_irrelevant_titles_are_rejected(title, reason_start):
    result = score_job(job(title), CS)
    assert not result.accepted
    assert result.reason.startswith(reason_start), result.reason


def test_exact_phrase_outranks_role_family():
    exact = score_job(job("Customer Service Executive"), CS)
    family = score_job(job("Customer Care Associate"), CS)
    assert exact.accepted and family.accepted
    assert exact.score > family.score


def test_hr_abbreviation_matches_both_ways():
    c = RelevanceCriteria(keywords=["HR Executive"], locations=["Mumbai"])
    assert score_job(job("Human Resources Executive", "Mumbai, Maharashtra, India"), c).score == 1.0
    assert score_job(job("Hr Executive", "Mumbai Metropolitan Region"), c).score == 1.0
    assert score_job(job("Human Resource Generalist", "Navi Mumbai"), c).accepted


def test_people_and_culture_is_hr():
    c = RelevanceCriteria(keywords=["HR Executive"])
    assert score_job(job("People & Culture Executive", location=None), c).accepted


def test_hr_does_not_match_inside_other_words():
    c = RelevanceCriteria(keywords=["HR Executive"])
    assert not score_job(job("Three Wheeler Sales Executive"), c).accepted
    assert expand_search_keywords("Three Wheeler Driver") == ["Three Wheeler Driver"]


@pytest.mark.parametrize("location, accepted", [
    ("Pune Division, Maharashtra, India", True),
    ("Pune/Pimpri-Chinchwad Area", True),
    ("Thane, Maharashtra, India", True),          # Mumbai metro
    ("Greater Hyderabad Area", True),
    ("MH, India", True),                           # Indeed reports only the state
    ("India", True),                               # city unknown
    ("Remote, India", True),
    ("Coimbatore South, Tamil Nadu, India", False),
    ("Gurgaon, Haryana, India", False),
    ("New Delhi, Delhi, India", False),
    ("Singapore", False),
    ("Remote - United States", False),
])
def test_location_filter(location, accepted):
    assert score_job(job("Customer Service Executive", location), CS).accepted is accepted


def test_uncertain_locations_rank_below_exact_city():
    city = score_job(job("Customer Service Executive", "Pune, Maharashtra, India"), CS).score
    state = score_job(job("Customer Service Executive", "MH, India"), CS).score
    assert state < city


def test_haryana_state_code_is_not_read_as_hr():
    c = RelevanceCriteria(keywords=["Customer Service"], locations=["Gurugram"])
    assert score_job(job("Customer Service Executive", "HR, India"), c).accepted
    assert not score_job(job("Customer Service Executive", "KA, India"), c).accepted


def test_remote_only_search_rejects_onsite():
    c = RelevanceCriteria(keywords=["Customer Service"], locations=["Remote"])
    assert score_job(job("Customer Service Executive", "Remote, India"), c).accepted
    assert not score_job(job("Customer Service Executive", "Pune, Maharashtra, India"), c).accepted
    c2 = RelevanceCriteria(keywords=["Customer Service"], work_mode="remote")
    assert not score_job(job("Customer Service Executive", "Pune"), c2).accepted


def test_seniority_words_the_user_searched_are_not_penalized():
    entry = RelevanceCriteria(keywords=["Customer Service"], max_experience_years=5)
    wants_manager = RelevanceCriteria(keywords=["Customer Service Manager"], max_experience_years=5)
    t = job("Customer Service Manager", location=None)
    assert score_job(t, wants_manager).score > score_job(t, entry).score


def test_senior_roles_rejected_for_fresher_profiles():
    fresher = RelevanceCriteria(keywords=["Customer Service"], max_experience_years=1)
    assert not score_job(job("Senior Customer Service Executive", location=None), fresher).accepted
    assert score_job(job("Customer Service Executive", location=None), fresher).accepted


@pytest.mark.parametrize("texts, expected", [
    (("2-5 Yrs",), 2),
    (("0 - 1 Yrs",), 0),
    ((None, "Requirements: 8+ years of experience in sales"), 8),
    ((None, "Minimum 3 years experience in customer support"), 3),
    ((None, "We have been in business for 25+ years serving clients."), None),
    ((None, "No experience needed"), None),
])
def test_parse_min_experience(texts, expected):
    assert parse_min_experience_years(*texts) == expected


def test_too_much_required_experience_is_rejected():
    c = RelevanceCriteria(keywords=["Customer Service"], max_experience_years=5)
    assert not score_job(job("Customer Service Lead", location=None, experience_requirements="8-12 Yrs"), c).accepted
    assert score_job(job("Customer Service Executive", location=None, experience_requirements="1-3 Yrs"), c).accepted


def test_profile_exclusions_apply():
    profile = {"excluded_keywords": ["Telecaller"], "excluded_companies": ["Revature"],
               "experience_range": {"max_years": 5}, "min_relevance_score": 0.6}
    c = build_criteria(profile, ["Customer Service"], [])
    assert not score_job(job("Telecaller Customer Service", location=None), c).accepted
    assert not score_job(job("Customer Service Executive", location=None, company="Revature Pvt Ltd"), c).accepted
    assert c.max_experience_years == 5 and c.min_score == 0.6


def test_min_score_threshold_is_configurable():
    loose = RelevanceCriteria(keywords=["Customer Service"], min_score=0.4)
    strict = RelevanceCriteria(keywords=["Customer Service"], min_score=0.95)
    family_title = job("Customer Care Associate", location=None)
    partial_title = job("Customer Success Associate", location=None)
    assert score_job(partial_title, loose).accepted
    assert not score_job(family_title, strict).accepted


# ---------------------------------------------------------------------------
# Search pipeline integration: the gate is applied to every source's results.
# ---------------------------------------------------------------------------

class _FakeJobSpy:
    calls = []

    def __init__(self, sites=None, country="India"):
        self.source_name = "jobspy"

    def fetch_jobs(self, keywords, locations=None, results_wanted=25, hours_old=None):
        _FakeJobSpy.calls.append({"keywords": keywords, "locations": locations})
        items = [
            job("Customer Service Executive", url="https://b/1"),
            job("Scrum Master", url="https://b/2"),
            job("Customer Support Associate", "Coimbatore, Tamil Nadu, India", url="https://b/3"),
            job("Senior Product Manager", url="https://b/4"),
        ]
        return items

    def record_attempt(self, db, success, error_message=None):
        pass


def test_search_stores_only_relevant_jobs(db, monkeypatch):
    monkeypatch.setattr(search_service, "JobSpySource", _FakeJobSpy)
    monkeypatch.setattr(search_service, "export_excel_workbook", lambda db: None)
    req = SearchStartRequest(keywords=["Customer Service"], locations=["Pune"], sources=["linkedin"])

    res = search_service.execute_job_search(db, req)

    assert (res.total_found, res.new_jobs_added, res.filtered_irrelevant) == (4, 1, 3)
    from backend.app.models.job import Job
    stored = db.query(Job).all()
    assert [j.title for j in stored] == ["Customer Service Executive"]
    assert stored[0].relevance_score == 1.0
    assert "customer service" in stored[0].match_reason.lower()


def test_profile_search_covers_every_category(db, monkeypatch):
    _FakeJobSpy.calls.clear()
    monkeypatch.setattr(search_service, "JobSpySource", _FakeJobSpy)
    monkeypatch.setattr(search_service, "export_excel_workbook", lambda db: None)
    profile = {"categories": [
        {"keywords": ["HR Executive", "HR Generalist"]},
        {"keywords": ["Customer Service", "Customer Care"]},
        {"keywords": ["Operations Associate"]},
    ], "locations": ["Pune"]}
    monkeypatch.setattr(search_service, "load_search_profile", lambda pid=None: profile)

    search_service.execute_job_search(db, SearchStartRequest(sources=["linkedin"]))

    assert _FakeJobSpy.calls[0]["keywords"] == ["HR Executive", "Customer Service", "Operations Associate", "HR Generalist"]


def test_import_api_applies_gate_when_keywords_given(client):
    payload = {
        "keywords": ["Customer Service"], "locations": ["Pune"],
        "jobs": [
            {"title": "Customer Service Executive", "company": "A", "location": "Pune",
             "source_platform": "company_site", "original_url": "https://a/1"},
            {"title": "Chief Of Staff", "company": "B", "location": "Pune",
             "source_platform": "company_site", "original_url": "https://b/1"},
        ],
    }
    body = client.post("/api/jobs/import", json=payload).json()
    assert body["new_jobs_added"] == 1
    assert body["filtered_irrelevant"] == 1
    assert body["rejected"][0]["title"] == "Chief Of Staff"

    ranked = client.get("/api/jobs?sort=relevance&min_relevance=0.9").json()
    assert [j["title"] for j in ranked["items"]] == ["Customer Service Executive"]


def test_init_db_adds_relevance_columns_to_old_database(tmp_path):
    from backend.app.database import session as session_module
    old = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with old.begin() as conn:
        conn.execute(text("CREATE TABLE jobs (id VARCHAR(64) PRIMARY KEY, title VARCHAR(255))"))
        conn.execute(text("INSERT INTO jobs (id, title) VALUES ('job_1', 'Kept')"))

    session_module._add_missing_columns(old)
    session_module._add_missing_columns(old)  # idempotent

    cols = {c["name"] for c in inspect(old).get_columns("jobs")}
    assert {"relevance_score", "match_reason"} <= cols
    with old.connect() as conn:
        assert conn.execute(text("SELECT title, relevance_score FROM jobs")).one() == ("Kept", None)
