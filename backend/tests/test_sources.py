from backend.app.sources.greenhouse import GreenhouseSource
from backend.app.sources.lever import LeverSource
from backend.app.sources.ashby import AshbySource

def test_source_instantiation():
    gh = GreenhouseSource()
    assert gh.source_name == "greenhouse"
    assert gh.is_official_api is True
    assert len(gh.boards) > 0

    lever = LeverSource()
    assert lever.source_name == "lever"
    assert lever.is_official_api is True
    assert len(lever.companies) > 0

    ashby = AshbySource()
    assert ashby.source_name == "ashby"
    assert ashby.is_official_api is True
    assert len(ashby.boards) > 0

def test_ats_fetch_empty_filter():
    # Test with dummy non-existent board to ensure graceful error handling
    gh = GreenhouseSource(boards=[{"name": "NonExistentBoard123xyz", "board_token": "non_existent_12345xyz"}])
    res = gh.fetch_jobs(keywords=["Executive"], results_wanted=5)
    assert isinstance(res, list)
    assert len(res) == 0

def test_source_multi_keyword_and_location():
    gh = GreenhouseSource(boards=[{"name": "NonExistentBoard123xyz", "board_token": "non_existent_12345xyz"}])
    # Pass multiple keywords and multiple locations
    res = gh.fetch_jobs(
        keywords=["HR Executive", "Operations", "Customer Service"],
        locations=["Mumbai", "Pune", "Remote"],
        results_wanted=5
    )
    assert isinstance(res, list)
    assert len(res) == 0
