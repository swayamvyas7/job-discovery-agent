from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session
from sqlalchemy import select

from backend.app.models.job import Job
from backend.app.models.search_history import SearchHistory
from backend.app.models.source_health import SourceHealth
from backend.app.config import settings
from backend.app.utils.logger import logger

# Professional Palette
HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
ZEBRA_FILL = PatternFill(start_color="F9FAFB", end_color="F9FAFB", fill_type="solid")
WHITE_FILL = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")

STATUS_STYLES = {
    "Shortlisted": {"fill": PatternFill(start_color="D4EDDA", end_color="D4EDDA", fill_type="solid"), "font": Font(color="155724", bold=True)},
    "Interested": {"fill": PatternFill(start_color="D1ECF1", end_color="D1ECF1", fill_type="solid"), "font": Font(color="0C5460", bold=True)},
    "Applied": {"fill": PatternFill(start_color="CCE5FF", end_color="CCE5FF", fill_type="solid"), "font": Font(color="004085", bold=True)},
    "Interview": {"fill": PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid"), "font": Font(color="856404", bold=True)},
    "Offer": {"fill": PatternFill(start_color="C3E6CB", end_color="C3E6CB", fill_type="solid"), "font": Font(color="155724", bold=True)},
    "Rejected": {"fill": PatternFill(start_color="F8D7DA", end_color="F8D7DA", fill_type="solid"), "font": Font(color="721C24")},
    "Not relevant": {"fill": PatternFill(start_color="E2E3E5", end_color="E2E3E5", fill_type="solid"), "font": Font(color="6C757D")},
    "Not reviewed": {"fill": PatternFill(start_color="F8F9FA", end_color="F8F9FA", fill_type="solid"), "font": Font(color="495057")}
}

THIN_BORDER = Border(
    left=Side(style='thin', color='D0D5DD'),
    right=Side(style='thin', color='D0D5DD'),
    top=Side(style='thin', color='D0D5DD'),
    bottom=Side(style='thin', color='D0D5DD')
)

def preserve_user_excel_edits(db: Session, excel_path: Path) -> int:
    """
    Reads existing Excel workbook before rewriting, detects any manually modified
    'Application Status' or 'Notes' keyed by Job ID, and persists them into SQLite.
    Returns the count of preserved/synchronized manual edits.
    """
    if not excel_path.exists():
        return 0

    preserved_count = 0
    seen_job_ids = set()
    try:
        wb = openpyxl.load_workbook(str(excel_path), data_only=True)
        # Prioritize Application Tracker first, then All Jobs
        target_sheets = [s for s in ["Application Tracker", "All Jobs"] if s in wb.sheetnames]

        for sheet_name in target_sheets:
            ws = wb[sheet_name]
            header_map: Dict[str, int] = {}
            for col_idx, cell in enumerate(ws[1], start=1):
                if cell.value:
                    header_map[str(cell.value).strip().lower()] = col_idx

            id_col = header_map.get("job id") or header_map.get("id")
            status_col = header_map.get("application status") or header_map.get("status")
            notes_col = header_map.get("notes")

            if not id_col:
                continue

            for row_idx in range(2, ws.max_row + 1):
                raw_id = ws.cell(row=row_idx, column=id_col).value
                if not raw_id:
                    continue
                job_id = str(raw_id).strip()

                if job_id in seen_job_ids:
                    continue

                raw_status = ws.cell(row=row_idx, column=status_col).value if status_col else None
                raw_notes = ws.cell(row=row_idx, column=notes_col).value if notes_col else None

                job = db.get(Job, job_id)
                if not job:
                    continue

                updated = False
                if raw_status and str(raw_status).strip() and str(raw_status).strip() != job.application_status:
                    job.application_status = str(raw_status).strip()
                    updated = True

                if raw_notes is not None:
                    cleaned_notes = str(raw_notes).strip()
                    if cleaned_notes != (job.notes or ""):
                        job.notes = cleaned_notes
                        updated = True

                if updated:
                    preserved_count += 1
                seen_job_ids.add(job_id)

        if preserved_count > 0:
            db.commit()
            logger.info(f"Preserved {preserved_count} user status/notes updates from existing Excel workbook.")
    except Exception as e:
        logger.warning(f"Could not read existing Excel file for preservation: {e}")

    return preserved_count


def style_worksheet(ws: openpyxl.worksheet.worksheet.Worksheet, status_col_idx: Optional[int] = None) -> None:
    """Applies frozen header, auto-filter, auto column sizing, and professional styling."""
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    # Style header row
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[1].height = 28

    # Style data rows and auto-fit columns
    for row_idx in range(2, ws.max_row + 1):
        ws.row_dimensions[row_idx].height = 20
        is_even = (row_idx % 2 == 0)
        default_fill = ZEBRA_FILL if is_even else WHITE_FILL

        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="center")

            # Check status formatting
            if status_col_idx and col_idx == status_col_idx and cell.value in STATUS_STYLES:
                st = STATUS_STYLES[cell.value]
                cell.fill = st["fill"]
                cell.font = st["font"]
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.fill = default_fill

    # Calculate readable column widths
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val_str = str(cell.value or "")
            if cell.hyperlink:
                val_str = "Link"
            if len(val_str) > max_len:
                max_len = len(val_str)
        # Bounded width between 12 and 45
        ws.column_dimensions[col_letter].width = max(12, min(max_len + 3, 45))


def _relevance_cell(job: Job):
    """Relevance as a number for sorting in Excel; 'Not scored' for legacy rows."""
    return job.relevance_score if job.relevance_score is not None else "Not scored"


def export_excel_workbook(db: Session, target_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Generates a 5-sheet Excel workbook with complete jobs, new jobs, manual tracker,
    search history, and source health. Preserves user edits.
    """
    out_path = target_path or settings.EXCEL_EXPORT_PATH
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. First sync any user edits from the current file
    preserved_count = preserve_user_excel_edits(db, out_path)

    # 2. Query data
    all_jobs = db.execute(select(Job).order_by(Job.first_discovered_at.desc())).scalars().all()
    cutoff_new = datetime.utcnow() - timedelta(days=2)
    new_jobs = [j for j in all_jobs if j.is_new or j.first_discovered_at >= cutoff_new]

    # Application tracker prioritizes non-rejected/actionable jobs, best matches first
    tracker_jobs = sorted(
        (j for j in all_jobs if j.application_status != "Not relevant"),
        key=lambda j: (j.relevance_score if j.relevance_score is not None else -1.0),
        reverse=True,
    )

    search_histories = db.execute(
        select(SearchHistory).order_by(SearchHistory.created_at.desc()).limit(100)
    ).scalars().all()

    source_healths = db.execute(
        select(SourceHealth).order_by(SourceHealth.source_name.asc())
    ).scalars().all()

    # 3. Create fresh workbook
    wb = openpyxl.Workbook()
    # Remove default sheet
    wb.remove(wb.active)

    # ----------------------------------------------------
    # Sheet 1: All Jobs
    # ----------------------------------------------------
    ws_all = wb.create_sheet(title="All Jobs")
    all_headers = [
        "Job ID", "Title", "Company", "Category", "Location", "Country",
        "Work Mode", "Employment Type", "Salary", "Currency", "Published Date",
        "Discovered Date", "Platform", "Verification", "Application Status", "Notes", "Job Link", "Apply Link",
        "Relevance", "Match Reason"
    ]
    ws_all.append(all_headers)

    for job in all_jobs:
        pub_str = job.publication_date.strftime("%Y-%m-%d") if job.publication_date else "Not stated"
        disc_str = job.first_discovered_at.strftime("%Y-%m-%d %H:%M")
        row = [
            job.id,
            job.title,
            job.company,
            job.category,
            job.location or "India",
            job.country or "India",
            job.work_mode,
            job.employment_type,
            job.salary_range or "Not disclosed",
            job.currency or "",
            pub_str,
            disc_str,
            job.source_platform,
            job.verification_status,
            job.application_status,
            job.notes or "",
            job.original_url,
            job.application_url or job.original_url,
            _relevance_cell(job),
            job.match_reason or ""
        ]
        ws_all.append(row)
        # Apply hyperlinks on last two cells
        last_row = ws_all.max_row
        if job.original_url:
            ws_all.cell(row=last_row, column=17).hyperlink = job.original_url
            ws_all.cell(row=last_row, column=17).font = Font(color="0000FF", underline="single")
        if job.application_url:
            ws_all.cell(row=last_row, column=18).hyperlink = job.application_url
            ws_all.cell(row=last_row, column=18).font = Font(color="0000FF", underline="single")

    style_worksheet(ws_all, status_col_idx=15)

    # ----------------------------------------------------
    # Sheet 2: New Jobs
    # ----------------------------------------------------
    ws_new = wb.create_sheet(title="New Jobs")
    ws_new.append(all_headers)
    for job in new_jobs:
        pub_str = job.publication_date.strftime("%Y-%m-%d") if job.publication_date else "Not stated"
        disc_str = job.first_discovered_at.strftime("%Y-%m-%d %H:%M")
        row = [
            job.id,
            job.title,
            job.company,
            job.category,
            job.location or "India",
            job.country or "India",
            job.work_mode,
            job.employment_type,
            job.salary_range or "Not disclosed",
            job.currency or "",
            pub_str,
            disc_str,
            job.source_platform,
            job.verification_status,
            job.application_status,
            job.notes or "",
            job.original_url,
            job.application_url or job.original_url,
            _relevance_cell(job),
            job.match_reason or ""
        ]
        ws_new.append(row)
        last_row = ws_new.max_row
        if job.original_url:
            ws_new.cell(row=last_row, column=17).hyperlink = job.original_url
            ws_new.cell(row=last_row, column=17).font = Font(color="0000FF", underline="single")
        if job.application_url:
            ws_new.cell(row=last_row, column=18).hyperlink = job.application_url
            ws_new.cell(row=last_row, column=18).font = Font(color="0000FF", underline="single")

    style_worksheet(ws_new, status_col_idx=15)

    # ----------------------------------------------------
    # Sheet 3: Application Tracker
    # (Clean sheet focused on manual tracking)
    # ----------------------------------------------------
    ws_tracker = wb.create_sheet(title="Application Tracker")
    tracker_headers = [
        "Job ID", "Application Status", "Notes", "Title", "Company", "Category",
        "Location", "Work Mode", "Salary", "Apply Link", "Platform", "Verification", "Discovered Date",
        "Relevance"
    ]
    ws_tracker.append(tracker_headers)

    for job in tracker_jobs:
        disc_str = job.first_discovered_at.strftime("%Y-%m-%d")
        row = [
            job.id,
            job.application_status,
            job.notes or "",
            job.title,
            job.company,
            job.category,
            job.location or "India",
            job.work_mode,
            job.salary_range or "Not disclosed",
            job.application_url or job.original_url,
            job.source_platform,
            job.verification_status,
            disc_str,
            _relevance_cell(job)
        ]
        ws_tracker.append(row)
        last_row = ws_tracker.max_row
        target_link = job.application_url or job.original_url
        if target_link:
            ws_tracker.cell(row=last_row, column=10).hyperlink = target_link
            ws_tracker.cell(row=last_row, column=10).font = Font(color="0000FF", underline="single")

    style_worksheet(ws_tracker, status_col_idx=2)

    # ----------------------------------------------------
    # Sheet 4: Search History
    # ----------------------------------------------------
    ws_hist = wb.create_sheet(title="Search History")
    hist_headers = [
        "Search ID", "Timestamp", "Search Query", "Category", "Location",
        "Sources Queried", "Total Found", "New Added", "Duplicates Skipped",
        "Errors", "Duration (s)", "Status"
    ]
    ws_hist.append(hist_headers)

    for h in search_histories:
        ws_hist.append([
            h.id,
            h.created_at.strftime("%Y-%m-%d %H:%M:%S"),
            h.search_term,
            h.category or "-",
            h.location or "-",
            h.sources_queried,
            h.total_found,
            h.new_jobs_added,
            h.duplicates_skipped,
            h.errors_count,
            round(h.duration_seconds, 2),
            h.status
        ])
    style_worksheet(ws_hist)

    # ----------------------------------------------------
    # Sheet 5: Source Health
    # ----------------------------------------------------
    ws_health = wb.create_sheet(title="Source Health")
    health_headers = [
        "Source Name", "Health Status", "Total Searches", "Successful Runs",
        "Failed Runs", "Consecutive Fails", "Last Success", "Last Attempt", "Last Error"
    ]
    ws_health.append(health_headers)

    for sh in source_healths:
        last_succ = sh.last_success_at.strftime("%Y-%m-%d %H:%M:%S") if sh.last_success_at else "Never"
        last_att = sh.last_attempt_at.strftime("%Y-%m-%d %H:%M:%S") if sh.last_attempt_at else "Never"
        ws_health.append([
            sh.source_name,
            sh.status.upper(),
            sh.total_attempts,
            sh.successful_runs,
            sh.failed_runs,
            sh.consecutive_failures,
            last_succ,
            last_att,
            sh.last_error or "None"
        ])
    style_worksheet(ws_health)

    # Save to disk
    wb.save(str(out_path))
    logger.info(f"Excel workbook exported successfully to {out_path}")

    return {
        "status": "success",
        "file_path": str(out_path.resolve()),
        "file_name": out_path.name,
        "total_jobs": len(all_jobs),
        "new_jobs": len(new_jobs),
        "tracked_jobs": len(tracker_jobs),
        "preserved_notes_count": preserved_count,
        "generated_at": datetime.utcnow()
    }
