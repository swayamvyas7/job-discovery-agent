import requests
import re
from datetime import datetime
from typing import Tuple, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select

from backend.app.models.job import Job
from backend.app.config import settings
from backend.app.utils.logger import logger

EXPIRED_PATTERNS = [
    r"job\s*(is\s*)?(no\s*longer|closed|expired)",
    r"position\s*(has\s*been|is)?\s*(filled|closed)",
    r"no\s*longer\s*accepting\s*applications",
    r"this\s*posting\s*has\s*expired",
    r"job\s*opening\s*is\s*not\s*active",
    r"404\s*not\s*found",
    r"page\s*not\s*found"
]

def verify_single_url(url: str, timeout: int = 8) -> Tuple[str, bool, Optional[str]]:
    """
    Checks an original or application URL to determine if the vacancy is active or expired.
    
    Returns:
        (verification_status, is_active, detail_message)
        verification_status: "verified", "possibly_active", "expired", "unverified"
    """
    if not url or not url.startswith(("http://", "https://")):
        return "unverified", False, "Invalid URL"

    headers = {
        "User-Agent": settings.USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9"
    }

    try:
        # First attempt HEAD to save bandwidth
        head_resp = requests.head(url, headers=headers, timeout=timeout, allow_redirects=True)
        if head_resp.status_code in (404, 410):
            return "expired", False, f"HTTP {head_resp.status_code} Not Found"

        # If HEAD returned 200 or 405 (Method Not Allowed), do a lightweight GET
        get_resp = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True, stream=True)

        if get_resp.status_code in (404, 410):
            return "expired", False, f"HTTP {get_resp.status_code} Page Removed"

        if get_resp.status_code == 200:
            # Read first 30KB to detect 'closed' or 'expired' keywords in the HTML
            content_chunk = ""
            for chunk in get_resp.iter_content(chunk_size=1024, decode_unicode=True):
                if chunk:
                    content_chunk += chunk
                if len(content_chunk) > 30000:
                    break

            content_lower = content_chunk.lower()
            for pattern in EXPIRED_PATTERNS:
                if re.search(pattern, content_lower):
                    return "expired", False, f"Page indicates job closed: {pattern}"

            return "verified", True, "HTTP 200 Active Page"

        # Non-200, non-404 status (e.g. 403, 500)
        return "possibly_active", True, f"HTTP {get_resp.status_code} Status"

    except requests.exceptions.SSLError:
        return "possibly_active", True, "SSL Certificate Error (site may still be active)"
    except requests.exceptions.Timeout:
        return "possibly_active", True, "Request Timeout"
    except requests.exceptions.ConnectionError:
        return "expired", False, "Connection refused / host unreachable"
    except Exception as e:
        logger.debug(f"Verification error for {url}: {e}")
        return "unverified", True, str(e)


def verify_active_jobs_batch(db: Session, max_jobs: int = 30) -> Tuple[int, int, int]:
    """
    Rechecks active jobs in the database whose last_verified_at is oldest.
    Never deletes expired jobs; marks verification_status='expired' and is_active=False.
    
    Returns:
        (total_checked, active_count, expired_count)
    """
    query = select(Job).where(Job.is_active == True).order_by(Job.last_verified_at.asc()).limit(max_jobs)
    jobs_to_check = db.execute(query).scalars().all()

    total_checked = 0
    active_count = 0
    expired_count = 0

    for job in jobs_to_check:
        target_url = job.application_url or job.original_url
        status, is_active, detail = verify_single_url(target_url)

        job.verification_status = status
        job.is_active = is_active
        job.last_verified_at = datetime.utcnow()

        total_checked += 1
        if is_active:
            active_count += 1
        else:
            expired_count += 1

    db.commit()
    logger.info(f"Verified {total_checked} jobs: {active_count} active, {expired_count} expired")
    return total_checked, active_count, expired_count
