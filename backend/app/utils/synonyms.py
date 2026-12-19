import re
from typing import List, Dict, Optional, Tuple

NON_TECH_CATEGORY_KEYWORDS: Dict[str, List[str]] = {
    "HR & Talent Acquisition": [
        "hr", "human resources", "talent acquisition", "recruiter", "recruitment",
        "people operations", "people partner", "talent partner", "hrbp", "hr executive",
        "hr generalist", "talent sourcer", "employee relations", "payroll", "people experience"
    ],
    "Operations & Administration": [
        "operations", "bizops", "business operations", "admin", "administrator",
        "administrative", "office manager", "executive assistant", "facilities",
        "program coordinator", "project coordinator", "operations coordinator",
        "process associate", "logistics coordinator"
    ],
    "Sales & Business Development": [
        "sales", "business development", "account executive", "bdr", "sdr",
        "inside sales", "client relationship", "sales coordinator", "lead generation",
        "key account manager", "field sales", "commercial associate"
    ],
    "Customer Support & Success": [
        "customer support", "customer success", "client success", "customer experience",
        "cx", "client servicing", "helpdesk", "support specialist", "customer care",
        "client support", "technical support"
    ],
    "Marketing & Communications": [
        "marketing", "social media", "content marketing", "digital marketing",
        "communications", "pr", "public relations", "brand marketing", "copywriter",
        "community manager", "seo specialist", "growth associate"
    ],
    "Finance & Accounting": [
        "accountant", "accounts executive", "finance associate", "billing",
        "accounts payable", "accounts receivable", "financial analyst", "bookkeeper",
        "audit associate", "tax associate"
    ],
    "Teaching & Training": [
        "teacher", "trainer", "educator", "instructor", "curriculum coordinator",
        "learning and development", "l&d associate", "tutor", "academic coordinator"
    ],
    "Healthcare & Clinic Administration": [
        "hospital administrator", "clinic coordinator", "patient care coordinator",
        "medical office", "healthcare administration", "front desk clinic"
    ],
    "Hospitality & Travel Management": [
        "hotel manager", "front desk", "guest relations", "travel consultant",
        "concierge", "hospitality associate", "event coordinator", "reservation executive"
    ]
}

TECHNICAL_EXCLUSION_KEYWORDS: List[str] = [
    r"\bsoftware\s*(engineer|developer)\b",
    r"\bfull\s*stack\b",
    r"\bback\s*end\b",
    r"\bfront\s*end\b",
    r"\bdevops\b",
    r"\bpython\s*(developer|engineer)\b",
    r"\bjava\s*(developer|engineer)\b",
    r"\breact\s*(developer|engineer|native)\b",
    r"\bcloud\s*architect\b",
    r"\bdata\s*(scientist|engineer)\b",
    r"\bmachine\s*learning\b",
    r"\bai\s*(engineer|researcher)\b",
    r"\bfirmware\b",
    r"\bqa\s*(automation|engineer)\b",
    r"\btech\s*lead\b",
    r"\bembedded\s*systems\b",
    r"\bsolutions?\s*architect\b",
    r"\bkubernetes\b",
    r"\bgolang\b",
    r"\bnode\.?js\b",
    r"\bc\+\+\s*(developer|engineer)\b",
    r"\bios\s*(developer|engineer)\b",
    r"\bandroid\s*(developer|engineer)\b",
    # Generic engineering titles. This system targets non-technical roles, so
    # "Customer Success Engineer" or "Sales & Application Engineering" are noise.
    r"\bengineer(s|ing)?\b",
    r"\bdeveloper\b",
    r"\bprogrammer\b",
    r"\barchitect\b",
    r"\bsap\b",
    r"\berp\s*consultant\b",
    r"\bscrum\s*master\b",
    r"\bsre\b",
]

# Only the title is checked against these generic patterns; descriptions of
# non-technical jobs routinely mention "our engineers" or "developer tools".
_DESCRIPTION_SAFE_PATTERNS = TECHNICAL_EXCLUSION_KEYWORDS[:8]

def is_technical_job(title: str, description: Optional[str] = None) -> Tuple[bool, Optional[str]]:
    """
    Checks if a job title or description strongly indicates a technical software/engineering role.
    Returns (is_tech, matched_keyword).
    """
    combined = f"{title or ''}".lower()
    for pattern in TECHNICAL_EXCLUSION_KEYWORDS:
        if re.search(pattern, combined):
            return True, pattern

    # If title is borderline, check description header
    if description:
        desc_snippet = description[:400].lower()
        for pattern in _DESCRIPTION_SAFE_PATTERNS:
            if re.search(pattern, desc_snippet):
                return True, pattern

    return False, None

def classify_job_category(title: str, description: Optional[str] = None, default_category: Optional[str] = None) -> str:
    """Classifies a job into a standard non-technical category based on title and keywords."""
    if default_category and default_category != "General / Non-Technical":
        return default_category

    text = f"{title or ''} {description[:300] if description else ''}".lower()

    best_category = "General / Non-Technical"
    max_matches = 0

    for category, keywords in NON_TECH_CATEGORY_KEYWORDS.items():
        matches = sum(1 for kw in keywords if kw in text)
        if matches > max_matches:
            max_matches = matches
            best_category = category

    return best_category

# ---------------------------------------------------------------------------
# Token normalization shared by query matching and relevance scoring
# ---------------------------------------------------------------------------

# Abbreviations are expanded on BOTH the query and the job title, so
# "HR Executive" matches "Human Resources Executive" and vice versa.
ABBREVIATIONS: Dict[str, str] = {
    "hr": "human resources",
    "hrbp": "human resources business partner",
    "resource": "resources",
    "sr": "senior",
    "jr": "junior",
    "exec": "executive",
    "asst": "assistant",
    "mgr": "manager",
    "ops": "operations",
    "operation": "operations",
    "operational": "operations",
    "bd": "business development",
    "bde": "business development executive",
    "bda": "business development associate",
    "bdm": "business development manager",
    "bdr": "business development representative",
    "sdr": "sales development representative",
    "csr": "customer service representative",
    "cse": "customer service executive",
    "csa": "customer service associate",
    "cx": "customer experience",
    "ea": "executive assistant",
    "pa": "personal assistant",
    "ta": "talent acquisition",
    "recruiter": "recruitment",
    "recruiting": "recruitment",
    "administrative": "admin",
    "administrator": "admin",
    "administration": "admin",
    "services": "service",
    "representatives": "representative",
    "executives": "executive",
    "associates": "associate",
    "specialists": "specialist",
    "centre": "center",
    "helpdesk": "help desk",
    "telecaller": "tele caller",
    "telesales": "tele sales",
    "counselor": "counsellor",
}

# Generic level/role words. They carry no information about the job's
# function, so "Customer Service Executive" is identified by {customer, service}.
LEVEL_TOKENS = {
    "executive", "associate", "specialist", "coordinator", "officer", "assistant",
    "representative", "rep", "analyst", "manager", "senior", "junior", "trainee",
    "intern", "internship", "lead", "head", "staff", "member", "generalist",
    "agent", "advisor", "adviser", "consultant", "i", "ii", "iii", "iv", "l1",
    "l2", "l3", "level", "grade", "fresher", "freshers", "entry", "team", "of",
    "and", "the", "for", "a", "an", "in", "to", "with", "at", "on", "job", "jobs",
    "role", "position", "hiring", "urgent", "required", "opening", "openings",
}


def normalize_text(text: Optional[str]) -> List[str]:
    """Lowercases, strips punctuation, and expands abbreviations into tokens."""
    if not text:
        return []
    lowered = str(text).lower().replace("&", " and ")
    lowered = re.sub(r"[^a-z0-9+ ]+", " ", lowered)
    tokens: List[str] = []
    for tok in lowered.split():
        tokens.extend(ABBREVIATIONS.get(tok, tok).split())
    return tokens


def contains_phrase(haystack_tokens: List[str], phrase: str) -> bool:
    """Word-boundary phrase match on normalized tokens ("hr" never matches "three")."""
    needle = " ".join(normalize_text(phrase))
    if not needle:
        return False
    return f" {needle} " in f" {' '.join(haystack_tokens)} "


# Role families: titles in the same family are considered the same kind of job.
# Phrases are written in plain English and normalized at match time.
ROLE_FAMILIES: Dict[str, List[str]] = {
    "customer_service": [
        "customer service", "customer support", "customer care", "customer experience",
        "customer contact", "customer relations", "client service", "client servicing",
        "client support", "help desk", "call center", "contact center", "voice process",
        "non voice", "voice chat", "chat support", "email support", "chat process",
        "international voice", "domestic voice", "inbound voice", "outbound voice",
        "voice and email", "voice and chat", "email process", "bpo",
    ],
    "customer_success": [
        "customer success", "client success", "customer onboarding", "account management",
    ],
    "hr": [
        "human resources", "talent acquisition", "recruitment", "people operations",
        "people partner", "people experience", "people and culture", "payroll", "employee relations",
        "talent sourcer", "talent sourcing", "onboarding specialist",
    ],
    "operations": [
        "operations", "back office", "process associate", "process executive",
        "mis executive", "logistics coordinator", "bizops",
    ],
    "sales": [
        "sales", "business development", "inside sales", "account executive",
        "lead generation", "key account", "field sales", "tele sales", "tele caller",
        "retail sales", "sales development",
    ],
    "marketing": [
        "marketing", "social media", "content writer", "content marketing",
        "digital marketing", "communications", "public relations", "copywriter",
        "seo", "community manager", "brand",
    ],
    "admin": [
        "admin", "office manager", "executive assistant", "personal assistant",
        "receptionist", "front office", "facilities", "office coordinator",
        "secretary", "data entry", "program coordinator", "project coordinator",
    ],
    "finance": [
        "accountant", "accounts", "accounting", "finance", "billing", "accounts payable",
        "accounts receivable", "bookkeeper", "bookkeeping", "audit", "tax", "invoice",
        "invoicing", "credit control", "collections",
    ],
    "teaching": [
        "teacher", "trainer", "educator", "instructor", "tutor", "faculty",
        "academic coordinator", "curriculum", "learning and development", "counsellor",
    ],
    "healthcare_admin": [
        "clinic coordinator", "patient care coordinator", "patient relations",
        "hospital administrator", "medical receptionist", "healthcare administration",
    ],
    "hospitality": [
        "front desk", "guest relations", "hotel", "hospitality", "travel consultant",
        "travel desk", "concierge", "reservation", "event coordinator",
    ],
}

# Extra concrete titles searched for each family (used for ATS keyword matching).
_FAMILY_SEARCH_VARIATIONS: Dict[str, List[str]] = {
    "customer_service": ["Customer Service Executive", "Customer Support Executive",
                         "Customer Care Executive", "Client Service Executive"],
    "customer_success": ["Customer Success Associate", "Customer Success Executive"],
    "hr": ["HR Executive", "Human Resources Associate", "HR Generalist",
           "People Operations Associate", "Talent Acquisition Coordinator"],
    "operations": ["Operations Associate", "Business Operations Coordinator",
                   "Operations Executive", "Process Associate"],
    "sales": ["Business Development Associate", "Inside Sales Executive",
              "Sales Coordinator", "Business Development Executive"],
    "marketing": ["Marketing Associate", "Digital Marketing Executive",
                  "Social Media Coordinator", "Content Marketing Specialist"],
    "admin": ["Admin Executive", "Office Administrator", "Executive Assistant"],
    "finance": ["Accounts Executive", "Junior Accountant", "Finance Associate"],
}


def families_for_query(query: str) -> List[str]:
    """Returns the role families a search keyword belongs to (may be empty)."""
    tokens = normalize_text(query)
    matched = []
    for family, phrases in ROLE_FAMILIES.items():
        if any(contains_phrase(tokens, p) for p in phrases):
            matched.append(family)
    return matched


def expand_search_keywords(primary_term: str) -> List[str]:
    """Expands a primary job search term into related title variations for broader coverage."""
    variations = [primary_term]
    for family in families_for_query(primary_term):
        variations.extend(_FAMILY_SEARCH_VARIATIONS.get(family, []))

    # Deduplicate while preserving order
    seen = set()
    deduped = []
    for v in variations:
        if v.lower() not in seen:
            seen.add(v.lower())
            deduped.append(v)

    return deduped
