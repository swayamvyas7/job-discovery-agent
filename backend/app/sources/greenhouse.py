import requests
import json
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime

from backend.app.sources.base import BaseJobSource
from backend.app.schemas.job import JobImportItem
from backend.app.config import settings
from backend.app.utils.normalizer import parse_publication_date
from backend.app.utils.logger import logger

class GreenhouseSource(BaseJobSource):
    source_name = "greenhouse"
    is_official_api = True

    def __init__(self, boards: Optional[List[Dict[str, Any]]] = None):
        self.boards = boards or self._load_default_boards()

    def _load_default_boards(self) -> List[Dict[str, Any]]:
        companies_file = settings.CONFIG_DIR / "companies.json"
        if companies_file.exists():
            try:
                with open(companies_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("greenhouse", [])
            except Exception as e:
                logger.warning(f"Could not load greenhouse companies from config: {e}")
        return [
            {"name": "Cloudflare", "board_token": "cloudflare"},
            {"name": "Stripe", "board_token": "stripe"},
            {"name": "Reddit", "board_token": "reddit"},
            {"name": "DoorDash", "board_token": "doordash"}
        ]

    def fetch_jobs(
        self,
        keywords: List[str],
        locations: Optional[List[str]] = None,
        results_wanted: int = 25,
        hours_old: Optional[int] = None
    ) -> List[JobImportItem]:
        results: List[JobImportItem] = []
        kw_lowers = [k.lower().strip() for k in keywords if k]
        loc_lowers = [l.lower().strip() for l in (locations or []) if l]

        for company_info in self.boards:
            board = company_info.get("board_token")
            company_name = company_info.get("name", board.title() if board else "Company")
            if not board:
                continue

            url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
            try:
                resp = requests.get(
                    url,
                    headers={"User-Agent": settings.USER_AGENT},
                    timeout=settings.REQUEST_TIMEOUT_SECONDS
                )
                if resp.status_code != 200:
                    logger.debug(f"Greenhouse board {board} returned status {resp.status_code}")
                    continue

                data = resp.json()
                jobs = data.get("jobs", [])

                for j in jobs:
                    title = j.get("title", "")
                    title_lower = title.lower()
                    loc_name = j.get("location", {}).get("name", "")
                    loc_lower = loc_name.lower()

                    # Match keywords
                    matches_keyword = any(k in title_lower for k in kw_lowers) if kw_lowers else True
                    if not matches_keyword:
                        continue

                    # Match location if specified
                    if loc_lowers:
                        matches_loc = any(loc in loc_lower for loc in loc_lowers) or "remote" in loc_lower or "anywhere" in loc_lower
                        if not matches_loc:
                            continue

                    # Dates
                    pub_date = parse_publication_date(j.get("first_published") or j.get("updated_at"))
                    upd_date = parse_publication_date(j.get("updated_at"))

                    dept = ""
                    depts = j.get("departments", [])
                    if depts and isinstance(depts, list):
                        dept = depts[0].get("name", "")

                    job_item = JobImportItem(
                        title=title,
                        company=company_name,
                        category=dept or "Operations & Administration",
                        description=j.get("content", ""),
                        location=loc_name or "Remote",
                        country="India" if "india" in loc_lower else "International",
                        work_mode="remote" if "remote" in loc_lower else "onsite",
                        employment_type="full-time",
                        publication_date=pub_date,
                        source_updated_date=upd_date,
                        source_platform="greenhouse",
                        original_url=j.get("absolute_url", ""),
                        application_url=j.get("absolute_url", ""),
                        verification_status="verified"
                    )
                    results.append(job_item)
                    if len(results) >= results_wanted:
                        break

            except Exception as e:
                logger.warning(f"Error querying Greenhouse board '{board}': {e}")

            if len(results) >= results_wanted:
                break

        return results
