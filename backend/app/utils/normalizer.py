import re
from datetime import datetime, date
from typing import Optional, Tuple
from dateutil import parser as date_parser

COMPANY_SUFFIXES = [
    r"\binc\.?\b", r"\bllc\.?\b", r"\bltd\.?\b", r"\bpvt\.?\s*ltd\.?\b",
    r"\bcorporation\b", r"\bcorp\.?\b", r"\bgmbh\b", r"\btechnologies\b",
    r"\bservices\b", r"\bsolutions\b", r"\bgroup\b", r"\bco\.?\b"
]

def normalize_company(company: Optional[str]) -> str:
    """Normalizes company names for deduplication while preserving brand identity."""
    if not company:
        return "Unknown Company"

    name = str(company).strip()
    clean = name.lower()

    # Remove common suffixes for matching
    for suffix in COMPANY_SUFFIXES:
        clean = re.sub(suffix, "", clean, flags=re.IGNORECASE)

    # Remove punctuation and multiple spaces
    clean = re.sub(r"[^\w\s]", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()

    # Return title-cased clean name or original if too short
    return clean.title() if len(clean) >= 2 else name

def normalize_title(title: Optional[str]) -> str:
    """Removes hiring badges, brackets, tags, and extra punctuation from job titles."""
    if not title:
        return "Untitled Position"

    text = str(title).strip()

    # Remove content in parenthesis/brackets like [Urgent], (Immediate Joiner), (Remote), (F/M)
    text = re.sub(r"\[.*?\]", "", text)
    text = re.sub(r"\((?!.*developer|.*engineer|.*lead).*?\)", "", text, flags=re.IGNORECASE)

    # Remove common hiring fluff
    fluff_patterns = [
        r"\bimmediate joiner\b", r"\burgent\b", r"\bhiring now\b",
        r"\blooking for\b", r"\bopenings?\b", r"\bvacanc(y|ies)\b",
        r"\b(m/f/d|m/w/d|f/m)\b"
    ]
    for pattern in fluff_patterns:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)

    # Clean punctuation and multiple whitespace
    text = re.sub(r"[^\w\s\-&/]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text.title() if text else "Untitled Position"

def normalize_work_mode(
    is_remote: Optional[bool] = None,
    location_text: Optional[str] = None,
    title_text: Optional[str] = None,
    description_text: Optional[str] = None
) -> str:
    """Determines work mode: 'remote', 'hybrid', 'onsite', or 'unknown'."""
    if is_remote is True:
        return "remote"

    combined = f"{location_text or ''} {title_text or ''} {description_text or ''}".lower()

    if "remote" in combined or "work from home" in combined or "wfh" in combined:
        if "hybrid" in combined:
            return "hybrid"
        return "remote"
    elif "hybrid" in combined:
        return "hybrid"
    elif "onsite" in combined or "on-site" in combined or "in-office" in combined:
        return "onsite"

    # Default to onsite if a physical location is present, otherwise unknown
    if location_text and len(location_text.strip()) > 1:
        return "onsite"

    return "unknown"

def normalize_employment_type(job_type: Optional[str]) -> str:
    """Normalizes employment type string to standard values."""
    if not job_type:
        return "unknown"

    jt = str(job_type).lower().strip()
    if "full" in jt:
        return "full-time"
    elif "part" in jt:
        return "part-time"
    elif "contract" in jt or "freelance" in jt:
        return "contract"
    elif "intern" in jt:
        return "internship"
    elif "temporary" in jt or "temp" in jt:
        return "temporary"
    return "unknown"

def parse_publication_date(val: Optional[object]) -> Optional[datetime]:
    """
    Safely parses actual publication date without fabricating dates.
    Returns None if date is absent, invalid, or relative without anchor.
    """
    if val is None or val == "" or str(val).lower() in ("none", "nan", "nat", "null"):
        return None

    if isinstance(val, datetime):
        return val

    if isinstance(val, date):
        return datetime.combine(val, datetime.min.time())

    val_str = str(val).strip()

    # Try standard ISO/dateutil parsing
    try:
        # Handles timestamps, YYYY-MM-DD, RFC dates
        parsed = date_parser.parse(val_str)
        # Protect against unrealistic years
        if 2000 <= parsed.year <= 2030:
            return parsed
    except Exception:
        pass

    # Check for Unix epoch milliseconds or seconds
    try:
        num = float(val_str)
        if num > 1e11: # milliseconds
            return datetime.fromtimestamp(num / 1000.0)
        elif num > 1e9: # seconds
            return datetime.fromtimestamp(num)
    except Exception:
        pass

    return None

def format_salary_range(
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
    currency: Optional[str] = None,
    interval: Optional[str] = None
) -> Tuple[Optional[str], Optional[str]]:
    """Returns formatted salary range string and currency code."""
    curr = currency.upper().strip() if currency else None

    if min_amount is None and max_amount is None:
        return None, curr

    interval_str = f" / {interval.lower()}" if interval else ""

    if min_amount is not None and max_amount is not None:
        if min_amount == max_amount:
            return f"{min_amount:,.0f}{interval_str}", curr
        return f"{min_amount:,.0f} - {max_amount:,.0f}{interval_str}", curr
    elif min_amount is not None:
        return f"From {min_amount:,.0f}{interval_str}", curr
    elif max_amount is not None:
        return f"Up to {max_amount:,.0f}{interval_str}", curr

    return None, curr
