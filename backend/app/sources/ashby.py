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

class AshbySource(BaseJobSource):
    source_name = "ashby"
    is_official_api = True

    def __init__(self, boards: Optional[List[Dict[str, Any]]] = None):
        self.boards = boards or self._load_default_boards()

    def _load_default_boards(self) -> List[Dict[str, Any]]:
        companies_file = settings.CONFIG_DIR / "companies.json"
        if companies_file.exists():
            try:
                with open(companies_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("ashby", [])
            except Exception as e:
                logger.warning(f"Could not load ashby companies from config: {e}")
        return [
            {"name": "Linear", "board_name": "linear"},
            {"name": "Ramp", "board_name": "ramp"},
            {"name": "Perplexity", "board_name": "perplexity"}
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
            board = company_info.get("board_name")
            company_name = company_info.get("name", board.title() if board else "Company")
            if not board:
                continue

            url = f"https://api.ashbyhq.com/posting-api/job-board/{board}"
            try:
                resp = requests.get(
                    url,
                    headers={"User-Agent": settings.USER_AGENT},
                    timeout=settings.REQUEST_TIMEOUT_SECONDS
                )
                if resp.status_code != 200:
                    logger.debug(f"Ashby board {board} returned status {resp.status_code}")
                    continue

                data = resp.json()
                jobs = data.get("jobs", [])

                for j in jobs:
                    title = j.get("title", "")
                    title_lower = title.lower()
                    loc_name = j.get("location", "")
                    loc_lower = loc_name.lower()

                    matches_keyword = any(k in title_lower for k in kw_lowers) if kw_lowers else True
                    if not matches_keyword:
                        continue

                    if loc_lowers:
                        matches_loc = any(loc in loc_lower for loc in loc_lowers) or "remote" in loc_lower or "global" in loc_lower
                        if not matches_loc:
                            continue

                    pub_date = parse_publication_date(j.get("publishedAt"))
                    is_remote = j.get("isRemote", False) or "remote" in loc_lower

                    job_item = JobImportItem(
                        title=title,
                        company=company_name,
                        category=j.get("department") or "Operations & Administration",
                        description=j.get("descriptionPlain") or j.get("descriptionHtml") or "",
                        location=loc_name or "Remote",
                        country="India" if "india" in loc_lower else "International",
                        work_mode="remote" if is_remote else "onsite",
                        employment_type=(j.get("employmentType") or "full-time").lower(),
                        publication_date=pub_date,
                        source_platform="ashby",
                        original_url=j.get("jobUrl", ""),
                        application_url=j.get("applyUrl") or j.get("jobUrl", ""),
                        verification_status="verified"
                    )
                    results.append(job_item)
                    if len(results) >= results_wanted:
                        break

            except Exception as e:
                logger.warning(f"Error querying Ashby board '{board}': {e}")

            if len(results) >= results_wanted:
                break

        return results
