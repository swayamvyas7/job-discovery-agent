"""
Relevance gate: decides whether a discovered vacancy actually matches what was searched.

Job boards (LinkedIn, Indeed, ...) return fuzzy matches, so every item from every
source is scored here before it is stored. A job is rejected outright for hard
mismatches (technical role, excluded keyword/company, too senior, wrong location,
too much required experience) and otherwise kept only if its title score clears
``min_score``.

Title score ladder (best match wins across all searched keywords):
    1.00  searched phrase appears in the title        "Customer Service Executive"
    0.90  all function words of the keyword present   "Representative Customer Service"
    0.75  title is in the same role family            "Customer Support Specialist"
    0.40  some function words overlap                 "Customer Success Manager"
    0.30  keyword only mentioned in the description
    0.00  nothing in common
"""
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple

from backend.app.schemas.job import JobImportItem
from backend.app.utils.normalizer import normalize_company
from backend.app.utils.synonyms import (
    LEVEL_TOKENS, ROLE_FAMILIES, contains_phrase, families_for_query,
    is_technical_job, normalize_text,
)

DEFAULT_MIN_SCORE = 0.6

SCORE_PHRASE = 1.0
SCORE_ALL_CORE_TOKENS = 0.9
SCORE_FAMILY = 0.75
SCORE_PARTIAL = 0.4
SCORE_DESCRIPTION_ONLY = 0.3

# Seniority handling for an entry/mid-level search (max experience <= 5 years).
EXECUTIVE_LEVEL_PHRASES = [
    "director", "vice president", "vp", "avp", "head", "chief", "president",
    "principal", "general manager", "ceo", "coo", "cfo", "cto", "cxo",
]
SENIOR_PHRASES = ["senior", "lead", "manager"]
SENIOR_PENALTY = 0.2
ASSISTANT_MANAGER_PENALTY = 0.1
EXECUTIVE_LEVEL_MAX_YEARS = 5   # above this, director/head roles are allowed
SENIOR_REJECT_MAX_YEARS = 2     # at or below this, senior/lead/manager are rejected

LOCATION_STATE_ONLY_PENALTY = 0.1
LOCATION_UNSPECIFIED_PENALTY = 0.15
REMOTE_WHEN_CITY_REQUESTED_PENALTY = 0.1

REMOTE_WORDS = {"remote", "anywhere", "wfh", "work from home"}

# City -> aliases that appear in job board location strings.
CITY_ALIASES: Dict[str, List[str]] = {
    "mumbai": ["mumbai", "bombay", "navi mumbai", "thane", "mumbai metropolitan", "andheri", "powai", "vashi"],
    "pune": ["pune", "pimpri", "chinchwad", "hinjewadi", "hinjawadi", "kharadi", "magarpatta", "hadapsar", "baner"],
    "bengaluru": ["bengaluru", "bangalore", "whitefield", "electronic city"],
    "delhi ncr": ["delhi", "new delhi", "ncr", "gurgaon", "gurugram", "noida", "greater noida", "ghaziabad", "faridabad"],
    "delhi": ["delhi", "new delhi", "ncr"],
    "gurugram": ["gurugram", "gurgaon"],
    "gurgaon": ["gurugram", "gurgaon"],
    "noida": ["noida", "greater noida"],
    "hyderabad": ["hyderabad", "secunderabad", "hitec city", "gachibowli"],
    "chennai": ["chennai", "madras"],
    "kolkata": ["kolkata", "calcutta"],
    "ahmedabad": ["ahmedabad", "gandhinagar"],
    "jaipur": ["jaipur"],
    "chandigarh": ["chandigarh", "mohali", "panchkula"],
    "kochi": ["kochi", "cochin"],
    "indore": ["indore"],
    "nagpur": ["nagpur"],
    "lucknow": ["lucknow"],
    "coimbatore": ["coimbatore"],
}

# City -> state names/codes, used when a board only reports the state ("MH, India").
CITY_STATES: Dict[str, List[str]] = {
    "mumbai": ["maharashtra", "mh"], "pune": ["maharashtra", "mh"], "nagpur": ["maharashtra", "mh"],
    "bengaluru": ["karnataka", "ka"], "hyderabad": ["telangana", "ts"],
    "chennai": ["tamil nadu", "tn"], "coimbatore": ["tamil nadu", "tn"],
    "delhi ncr": ["delhi", "dl", "haryana", "hr", "uttar pradesh", "up"],
    "delhi": ["delhi", "dl"], "gurugram": ["haryana", "hr"], "gurgaon": ["haryana", "hr"],
    "noida": ["uttar pradesh", "up"], "lucknow": ["uttar pradesh", "up"],
    "kolkata": ["west bengal", "wb"], "ahmedabad": ["gujarat", "gj"], "jaipur": ["rajasthan", "rj"],
    "kochi": ["kerala", "kl"], "chandigarh": ["chandigarh", "ch", "punjab", "pb"], "indore": ["madhya pradesh", "mp"],
}

# A location naming one of these (and not India) is outside the target country.
FOREIGN_MARKERS = [
    "united states", "usa", "us", "united kingdom", "uk", "london", "singapore", "dubai",
    "uae", "abu dhabi", "saudi", "riyadh", "qatar", "doha", "germany", "berlin", "france",
    "paris", "netherlands", "amsterdam", "ireland", "dublin", "canada", "toronto",
    "australia", "sydney", "philippines", "manila", "malaysia", "japan", "tokyo",
    "new york", "san francisco", "california", "texas", "europe", "emea", "americas",
    "latam", "north america", "spain", "poland", "mexico", "brazil",
]

_EXPERIENCE_RANGE = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|–|to)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b")
_EXPERIENCE_MIN = re.compile(
    r"(?:(?:minimum|min\.?|at\s*least|atleast)\s*(?:of\s*)?(\d{1,2})\s*\+?\s*(?:years?|yrs?)"
    r"|(\d{1,2})\s*\+\s*(?:years?|yrs?))\b"
)
_EXPERIENCE_CONTEXT = re.compile(r"experience|exp\b|experienced")
_DESCRIPTION_SCAN_CHARS = 4000


@dataclass
class RelevanceCriteria:
    """What the user is looking for. Empty keywords/locations disable those checks."""
    keywords: List[str] = field(default_factory=list)
    locations: List[str] = field(default_factory=list)
    excluded_keywords: List[str] = field(default_factory=list)
    excluded_companies: List[str] = field(default_factory=list)
    max_experience_years: Optional[int] = None
    work_mode: Optional[str] = None  # "remote" restricts to remote jobs; others don't filter
    country: Optional[str] = "India"
    min_score: float = DEFAULT_MIN_SCORE


@dataclass
class RelevanceResult:
    score: float
    accepted: bool
    reason: str


_COMPANY_LEGAL_SUFFIX = re.compile(
    r"\b(private|pvt|limited|ltd|llp|llc|inc|incorporated|corp|corporation|co|gmbh|plc)\b\.?"
)


def _company_key(name: Optional[str]) -> str:
    """Company name without legal suffixes, so 'Revature Pvt Ltd' == 'Revature'.

    (normalize_company is not used: it leaves 'Pvt' behind, and it also feeds the
    dedup canonical IDs, so it can't be changed without re-keying stored jobs.)
    """
    lowered = _COMPANY_LEGAL_SUFFIX.sub(" ", normalize_company(name).lower())
    return " ".join(lowered.split())


def _has_any(tokens: List[str], phrases: Iterable[str]) -> Optional[str]:
    for p in phrases:
        if contains_phrase(tokens, p):
            return p
    return None


def _core_tokens(tokens: List[str]) -> Set[str]:
    core = {t for t in tokens if t not in LEVEL_TOKENS}
    return core or set(tokens)


def score_title(title: str, description: Optional[str], keywords: List[str]) -> Tuple[float, str]:
    """Returns (score, reason) for how well a title matches any searched keyword."""
    if not keywords:
        return SCORE_PHRASE, "no keyword filter"

    title_tokens = normalize_text(title)
    title_set = set(title_tokens)
    best, why = 0.0, "title unrelated to searched roles"

    for kw in keywords:
        kw_tokens = normalize_text(kw)
        if not kw_tokens:
            continue
        if contains_phrase(title_tokens, kw):
            return SCORE_PHRASE, f"title contains '{kw}'"
        core = _core_tokens(kw_tokens)
        if core <= title_set and SCORE_ALL_CORE_TOKENS > best:
            best, why = SCORE_ALL_CORE_TOKENS, f"title has all key words of '{kw}'"
            continue
        for family in families_for_query(kw):
            hit = _has_any(title_tokens, ROLE_FAMILIES[family])
            if hit and SCORE_FAMILY > best:
                best, why = SCORE_FAMILY, f"same role family as '{kw}' ({hit})"
        if core & title_set and SCORE_PARTIAL > best:
            best, why = SCORE_PARTIAL, f"partial overlap with '{kw}'"

    if best < SCORE_DESCRIPTION_ONLY and description:
        desc_tokens = normalize_text(description[:_DESCRIPTION_SCAN_CHARS])
        for kw in keywords:
            if contains_phrase(desc_tokens, kw):
                return SCORE_DESCRIPTION_ONLY, f"'{kw}' only in description"
    return best, why


def parse_min_experience_years(*texts: Optional[str]) -> Optional[int]:
    """Smallest required-experience lower bound found in the given texts, if any.

    The first text is treated as a dedicated experience field (e.g. Naukri's
    "2-5 Yrs"); later texts are free-form descriptions, where a number only counts
    if the word "experience" is nearby, so "founded 10+ years ago" is ignored.
    """
    found: List[int] = []
    for idx, text in enumerate(texts):
        if not text:
            continue
        lowered = str(text).lower()[:_DESCRIPTION_SCAN_CHARS]
        for pattern in (_EXPERIENCE_RANGE, _EXPERIENCE_MIN):
            for m in pattern.finditer(lowered):
                if idx > 0:
                    window = lowered[max(0, m.start() - 80): m.end() + 80]
                    if not _EXPERIENCE_CONTEXT.search(window):
                        continue
                value = next(g for g in m.groups() if g is not None)
                found.append(int(value))
    return min(found) if found else None


def _seniority_check(title_tokens: List[str], keyword_tokens: Set[str],
                     max_years: Optional[int]) -> Tuple[bool, float, Optional[str]]:
    """Returns (reject, penalty, note). Words the user searched for are never penalized."""
    if max_years is None:
        return False, 0.0, None
    if max_years <= EXECUTIVE_LEVEL_MAX_YEARS:
        for phrase in EXECUTIVE_LEVEL_PHRASES:
            if contains_phrase(title_tokens, phrase) and not set(normalize_text(phrase)) <= keyword_tokens:
                return True, 0.0, f"too senior ('{phrase}') for <= {max_years} yrs"
    if contains_phrase(title_tokens, "assistant manager") and "manager" not in keyword_tokens:
        return False, ASSISTANT_MANAGER_PENALTY, "assistant manager"
    for phrase in SENIOR_PHRASES:
        if contains_phrase(title_tokens, phrase) and phrase not in keyword_tokens:
            if max_years <= SENIOR_REJECT_MAX_YEARS:
                return True, 0.0, f"too senior ('{phrase}') for <= {max_years} yrs"
            return False, SENIOR_PENALTY, f"seniority '{phrase}'"
    return False, 0.0, None


def _city_key(location: str) -> str:
    return " ".join(normalize_text(location.replace("-", " ")))


def _location_check(item: JobImportItem, criteria: RelevanceCriteria) -> Tuple[bool, float, Optional[str]]:
    """Returns (reject, penalty, note) for the job's location against the requested ones."""
    loc_text = item.location or ""
    # Location strings are not titles: don't expand "HR" (Haryana) into "human resources".
    loc_tokens = re.sub(r"[^a-z0-9 ]+", " ", loc_text.lower()).split()
    loc_padded = f" {' '.join(loc_tokens)} "
    in_india = " india " in loc_padded

    def mentions(phrase: str) -> bool:
        return f" {phrase} " in loc_padded

    is_remote = (item.work_mode or "").lower() == "remote" or any(mentions(w) for w in REMOTE_WORDS)
    foreign = next((m for m in FOREIGN_MARKERS if mentions(m)), None)
    if criteria.country and criteria.country.lower() == "india" and foreign and not in_india:
        return True, 0.0, f"outside India ({foreign})"

    if criteria.work_mode == "remote" and not is_remote:
        return True, 0.0, "not remote"

    requested = [_city_key(l) for l in criteria.locations if l and l.strip()]
    remote_requested = any(r in REMOTE_WORDS for r in requested)
    cities = [r for r in requested if r not in REMOTE_WORDS and r not in {"india", "any"}]
    if not cities:
        if remote_requested and not is_remote:
            return True, 0.0, "only remote jobs requested"
        return False, 0.0, None

    for city in cities:
        for alias in CITY_ALIASES.get(city, [city]):
            if mentions(alias):
                return False, 0.0, None

    if is_remote:
        if remote_requested:
            return False, 0.0, None
        return False, REMOTE_WHEN_CITY_REQUESTED_PENALTY, "remote role"

    known_city_mentioned = any(
        mentions(alias) for aliases in CITY_ALIASES.values() for alias in aliases
    )
    if not known_city_mentioned:
        for city in cities:
            if any(mentions(state) for state in CITY_STATES.get(city, [])):
                return False, LOCATION_STATE_ONLY_PENALTY, "state-level location only"
        meaningful = [t for t in loc_tokens if t not in {"india", "in"}]
        if not meaningful:
            return False, LOCATION_UNSPECIFIED_PENALTY, "city not specified"

    return True, 0.0, f"location '{loc_text}' not in {', '.join(criteria.locations)}"


def score_job(item: JobImportItem, criteria: RelevanceCriteria) -> RelevanceResult:
    """Scores one vacancy against the search criteria."""
    def reject(reason: str) -> RelevanceResult:
        return RelevanceResult(score=0.0, accepted=False, reason=reason)

    is_tech, pattern = is_technical_job(item.title, item.description)
    if is_tech:
        return reject(f"technical role ({pattern})")

    title_tokens = normalize_text(item.title)
    for excluded in criteria.excluded_keywords:
        if contains_phrase(title_tokens, excluded):
            return reject(f"excluded keyword '{excluded}'")

    if criteria.excluded_companies:
        company_key = _company_key(item.company)
        for excluded in criteria.excluded_companies:
            if _company_key(excluded) == company_key:
                return reject(f"excluded company '{excluded}'")

    keyword_tokens = {t for kw in criteria.keywords for t in normalize_text(kw)}
    too_senior, seniority_penalty, seniority_note = _seniority_check(
        title_tokens, keyword_tokens, criteria.max_experience_years
    )
    if too_senior:
        return reject(seniority_note)

    if criteria.max_experience_years is not None:
        min_required = parse_min_experience_years(item.experience_requirements, item.description)
        if min_required is not None and min_required > criteria.max_experience_years:
            return reject(f"needs {min_required}+ yrs (max {criteria.max_experience_years})")

    bad_location, location_penalty, location_note = _location_check(item, criteria)
    if bad_location:
        return reject(location_note)

    title_score, title_reason = score_title(item.title, item.description, criteria.keywords)
    score = max(0.0, round(title_score - seniority_penalty - location_penalty, 2))
    notes = [title_reason] + [n for n in (seniority_note, location_note) if n]
    reason = "; ".join(notes)
    if score < criteria.min_score:
        return RelevanceResult(score=score, accepted=False, reason=f"low relevance: {reason}")
    return RelevanceResult(score=score, accepted=True, reason=reason)


def build_criteria(
    profile: Dict,
    keywords: Optional[List[str]],
    locations: Optional[List[str]],
    work_mode: Optional[str] = None,
    min_score: Optional[float] = None,
) -> RelevanceCriteria:
    """Combines a search profile with per-run overrides into relevance criteria."""
    experience = profile.get("experience_range") or {}
    max_years = experience.get("max_years")
    countries = profile.get("countries") or ["India"]
    profile_min = profile.get("min_relevance_score")
    return RelevanceCriteria(
        keywords=list(keywords or []),
        locations=list(locations or []),
        excluded_keywords=list(profile.get("excluded_keywords") or []),
        excluded_companies=list(profile.get("excluded_companies") or []),
        max_experience_years=int(max_years) if max_years is not None else None,
        work_mode=(work_mode or "").lower() or None,
        country=countries[0] if len(countries) == 1 else None,
        min_score=min_score if min_score is not None else (
            float(profile_min) if profile_min is not None else DEFAULT_MIN_SCORE
        ),
    )
