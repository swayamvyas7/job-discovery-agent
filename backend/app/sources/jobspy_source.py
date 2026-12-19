import pandas as pd
from typing import Any, Dict, Iterable, List, Optional
from datetime import datetime

from backend.app.sources.base import BaseJobSource
from backend.app.schemas.job import JobImportItem
from backend.app.config import settings
from backend.app.utils.normalizer import parse_publication_date, format_salary_range
from backend.app.utils.logger import logger

MIN_RESULTS_PER_QUERY = 10
MAX_RESULTS_PER_QUERY = 50


class JobSpySource(BaseJobSource):
    source_name = "jobspy"
    is_official_api = False

    def __init__(self, sites: Optional[List[str]] = None, country: str = "India"):
        # JobSpy 1.4.1 supported sites
        self.sites = sites or ["indeed", "linkedin", "glassdoor", "google", "naukri", "bayt"]
        self.country = country

    def fetch_jobs(
        self,
        keywords: List[str],
        locations: Optional[List[str]] = None,
        results_wanted: int = 25,
        hours_old: Optional[int] = 168
    ) -> List[JobImportItem]:
        """
        Queries every site once for every (keyword, location) pair, asking each for
        ``results_wanted`` jobs. Requests = keywords x locations x sites; no board or
        location is skipped because an earlier one filled a shared budget. Results
        are unfiltered: the caller must apply the relevance gate.
        """
        from jobspy import scrape_jobs

        results: List[JobImportItem] = []
        locs = [l.strip() for l in (locations or ["Mumbai"]) if l.strip()]
        kws = [k.strip() for k in (keywords or ["HR Executive"]) if k.strip()]
        seen_urls = set()

        # The relevance gate drops a large share, so never ask a board for too few.
        per_query_limit = min(MAX_RESULTS_PER_QUERY, max(MIN_RESULTS_PER_QUERY, results_wanted))

        for kw in kws:
            kw_collected = 0
            for loc in locs:
                for site in self.sites:
                    site_clean = str(site).lower().strip()

                    is_remote_val = loc.lower() in ("remote", "any", "hybrid")
                    loc_query = "India" if is_remote_val else loc

                    logger.info(f"Querying JobSpy site '{site_clean}' for '{kw}' in '{loc}'...")

                    try:
                        # Call JobSpy with exact supported parameters
                        df: pd.DataFrame = scrape_jobs(
                            site_name=[site_clean],
                            search_term=kw,
                            location=loc_query,
                            is_remote=is_remote_val,
                            results_wanted=per_query_limit,
                            hours_old=hours_old or settings.DEFAULT_SEARCH_HOURS_OLD,
                            country_indeed=self.country,
                            description_format="markdown",
                            verbose=0
                        )

                        if df is None or df.empty:
                            logger.debug(f"JobSpy site '{site_clean}' returned 0 jobs for '{kw}' in '{loc}'.")
                            continue

                        for _, row in df.iterrows():
                            title = str(row.get("title") or "").strip()
                            company = str(row.get("company") or "").strip()
                            job_url = str(row.get("job_url") or "").strip()
                            if not title or not company or not job_url or job_url == "nan":
                                continue
                            if job_url in seen_urls:
                                continue
                            seen_urls.add(job_url)

                            job_url_direct = str(row.get("job_url_direct") or "").strip()
                            app_url = job_url_direct if (job_url_direct and job_url_direct != "nan") else job_url

                            # Format salary
                            min_amt = row.get("min_amount") if pd.notna(row.get("min_amount")) else None
                            max_amt = row.get("max_amount") if pd.notna(row.get("max_amount")) else None
                            currency = str(row.get("currency")) if pd.notna(row.get("currency")) else "INR"
                            interval = str(row.get("interval")) if pd.notna(row.get("interval")) else None
                            salary_str, curr_str = format_salary_range(min_amt, max_amt, currency, interval)

                            # Date posted
                            date_posted = row.get("date_posted")
                            pub_date = parse_publication_date(date_posted)

                            remote_row = row.get("is_remote")
                            is_remote_job = bool(remote_row) if pd.notna(remote_row) else is_remote_val

                            desc = str(row.get("description") or "")
                            if desc == "nan":
                                desc = ""

                            # Naukri reports required experience (e.g. "2-5 Yrs").
                            exp_raw = row.get("experience_range")
                            experience = str(exp_raw).strip() if pd.notna(exp_raw) and str(exp_raw).strip() else None

                            item = JobImportItem(
                                title=title,
                                company=company,
                                category="General / Non-Technical",
                                description=desc,
                                experience_requirements=experience,
                                location=str(row.get("location") or loc),
                                country=self.country,
                                work_mode="remote" if is_remote_job else ("hybrid" if "hybrid" in loc.lower() else "onsite"),
                                employment_type=str(row.get("job_type") or "unknown"),
                                salary_range=salary_str,
                                currency=curr_str,
                                publication_date=pub_date,
                                source_platform=site_clean,
                                original_url=job_url,
                                application_url=app_url,
                                verification_status="unverified"
                            )
                            results.append(item)
                            kw_collected += 1

                    except Exception as e:
                        logger.warning(f"JobSpy scrape failed on site '{site_clean}' for '{kw}' in '{loc}': {e}")

            logger.info(f"Completed search for keyword '{kw}': fetched {kw_collected} jobs across {len(locs)} location(s).")

        return results
