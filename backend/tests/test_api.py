def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"

def test_import_and_list_jobs(client):
    payload = {
        "jobs": [
            {
                "title": "Operations Associate",
                "company": "Swiggy",
                "category": "Operations & Business Operations",
                "location": "Bengaluru",
                "source_platform": "greenhouse",
                "original_url": "https://boards.greenhouse.io/swiggy/jobs/555",
                "salary_range": "400,000 - 600,000",
                "currency": "INR",
                "work_mode": "onsite"
            },
            {
                "title": "Customer Success Specialist",
                "company": "Freshworks",
                "category": "Customer Support & Success",
                "location": "Chennai",
                "source_platform": "lever",
                "original_url": "https://jobs.lever.co/freshworks/777",
                "work_mode": "remote"
            }
        ]
    }

    import_res = client.post("/api/jobs/import", json=payload)
    assert import_res.status_code == 200
    import_data = import_res.json()
    assert import_data["new_jobs_added"] == 2

    # List all jobs
    list_res = client.get("/api/jobs")
    assert list_res.status_code == 200
    list_data = list_res.json()
    assert list_data["total"] == 2

    # Filter by company
    comp_res = client.get("/api/jobs?company=Swiggy")
    assert comp_res.status_code == 200
    assert comp_res.json()["total"] == 1
    assert comp_res.json()["items"][0]["company"] == "Swiggy"

    # Filter by work mode
    remote_res = client.get("/api/jobs?work_mode=remote")
    assert remote_res.status_code == 200
    assert remote_res.json()["total"] == 1
    assert remote_res.json()["items"][0]["company"] == "Freshworks"

def test_update_job_status_and_notes(client):
    # Import a job first
    payload = {
        "jobs": [
            {
                "title": "Business Development Associate",
                "company": "Zomato",
                "location": "Delhi NCR",
                "source_platform": "jobspy",
                "original_url": "https://linkedin.com/jobs/view/999"
            }
        ]
    }
    client.post("/api/jobs/import", json=payload)

    # Get job id
    jobs = client.get("/api/jobs?company=Zomato").json()["items"]
    job_id = jobs[0]["id"]

    # Patch status and notes
    patch_res = client.patch(
        f"/api/jobs/{job_id}",
        json={"application_status": "Applied", "notes": "Application submitted via company portal."}
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["application_status"] == "Applied"
    assert updated["notes"] == "Application submitted via company portal."

def test_excel_export_api(client):
    res = client.post("/api/export/excel")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert "file_path" in data

def test_config_profiles_api(client):
    res = client.get("/api/config/profiles")
    assert res.status_code == 200
    data = res.json()
    assert "active_profile" in data
    assert "profiles" in data
