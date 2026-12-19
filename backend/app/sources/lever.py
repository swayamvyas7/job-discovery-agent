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

class LeverSource(BaseJobSource):
    source_name = "lever"
    is_official_api = True

    def __init__(self, companies: Optional[List[Dict[str, Any]]] = None):
        self.companies = companies or self._load_default_companies()

    def _load_default_companies(self) -> List[Dict[str, Any]]:
        companies_file = settings.CONFIG_DIR / "companies.json"
        if companies_file.exists():
            try:
                with open(companies_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get("lever", [])
            except Exception as e:
                logger.warning(f"Could not load lever companies from config: {e}")
        return [
            {"name": "Spotify", "company_slug": "spotify"},
            {"name": "Palantir", "company_slug": "palantir"},
            {"name": "Brex", "company_slug": "brex"}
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

        for company_info in self.companies:
            slug = company_info.get("company_slug")
            company_name = company_info.get("name", slug.title() if slug else "Company")
            if not slug:
                continue

            url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
            try:
                resp = requests.get(
                    url,
                    headers={"User-Agent": settings.USER_AGENT},
                    timeout=settings.REQUEST_TIMEOUT_SECONDS
                )
                if resp.status_code != 200:
                    logger.debug(f"Lever slug {slug} returned status {resp.status_code}")
                    continue

                jobs = resp.json()
                if not isinstance(jobs, list):
                    continue

                for j in jobs:
                    title = j.get("text", "")
                    title_lower = title.lower()

                    categories = j.get("categories", {}) or {}
                    loc_name = categories.get("location", "")
                    loc_lower = loc_name.lower()

                    matches_keyword = any(k in title_lower for k in kw_lowers) if kw_lowers else True
                    if not matches_keyword:
                        continue

                    if loc_lowers:
                        matches_loc = any(loc in loc_lower for loc in loc_lowers) or "remote" in loc_lower or "all" in loc_lower
                        if not matches_loc:
                            continue

                    created_at_ms = j.get("createdAt")
                    pub_date = parse_publication_date(created_at_ms)

                    workplace_type = j.get("workplaceType", "").lower()
                    work_mode = "remote" if workplace_type == "remote" or "remote" in loc_lower else "onsite"

                    dept = categories.get("department") or categories.get("team") or ""
                    desc = j.get("descriptionPlain") or j.get("description") or ""

                    job_item = JobImportItem(
                        title=title,
                        company=company_name,
                        category=dept or "Operations & Administration",
                        description=desc,
                        location=loc_name or "Remote",
                        country="India" if "india" in loc_lower else "International",
                        work_mode=work_mode,
                        employment_type=categories.get("commitment", "full-time").lower(),
                        publication_date=pub_date,
                        source_platform="lever",
                        original_url=j.get("hostedUrl", ""),
                        application_url=j.get("applyUrl") or j.get("hostedUrl", ""),
                        verification_status="verified"
                    )
                    results.append(job_item)
                    if len(results) >= results_wanted:
                        break

            except Exception as e:
                logger.warning(f"Error querying Lever slug '{slug}': {e}")

            if len(results) >= results_wanted:
                break

        return results
