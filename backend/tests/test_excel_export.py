import openpyxl
from datetime import datetime
from backend.app.models.job import Job
from backend.app.services.excel_exporter import export_excel_workbook

def test_excel_export_and_preservation(db, tmp_path):
    excel_file = tmp_path / "test_tracker.xlsx"

    # Seed job in DB
    job1 = Job(
        id="job_001",
        title="People Operations Associate",
        company="Razorpay",
        category="Human Resources & Talent Acquisition",
        location="Bengaluru",
        country="India",
        work_mode="hybrid",
        employment_type="full-time",
        source_platform="greenhouse",
        original_url="https://boards.greenhouse.io/razorpay/jobs/1",
        application_url="https://boards.greenhouse.io/razorpay/jobs/1#app",
        application_status="Not reviewed",
        notes="",
        canonical_id="can_001",
        verification_status="verified",
        first_discovered_at=datetime.utcnow(),
        last_verified_at=datetime.utcnow()
    )
    db.add(job1)
    db.commit()

    # Step 1: Export initial Excel
    res1 = export_excel_workbook(db, target_path=excel_file)
    assert res1["status"] == "success"
    assert excel_file.exists()

    # Inspect generated workbook sheets
    wb = openpyxl.load_workbook(str(excel_file))
    assert set(wb.sheetnames) == {
        "All Jobs", "New Jobs", "Application Tracker", "Search History", "Source Health"
    }

    # Step 2: Simulate User modifying status and notes in Excel (Application Tracker sheet)
    ws_tracker = wb["Application Tracker"]
    # Row 2 is the first job row
    assert ws_tracker.cell(row=2, column=1).value == "job_001"
    # Column 2 is Application Status
    ws_tracker.cell(row=2, column=2).value = "Shortlisted"
    # Column 3 is Notes
    ws_tracker.cell(row=2, column=3).value = "Spoke with recruiter on phone. Great cultural fit."
    wb.save(str(excel_file))

    # Step 3: Re-export workbook (simulating next morning's discovery run)
    res2 = export_excel_workbook(db, target_path=excel_file)
    assert res2["status"] == "success"
    assert res2["preserved_notes_count"] >= 1

    # Step 4: Verify DB was updated with user edits
    db.refresh(job1)
    assert job1.application_status == "Shortlisted"
    assert job1.notes == "Spoke with recruiter on phone. Great cultural fit."

    # Step 5: Verify new workbook reflects the preserved edits
    wb_after = openpyxl.load_workbook(str(excel_file))
    ws_after = wb_after["Application Tracker"]
    assert ws_after.cell(row=2, column=2).value == "Shortlisted"
    assert ws_after.cell(row=2, column=3).value == "Spoke with recruiter on phone. Great cultural fit."
