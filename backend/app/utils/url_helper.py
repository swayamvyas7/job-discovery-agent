import urllib.parse
from typing import Optional

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "ref", "referer", "referrer", "source", "gh_jid", "gh_src", "lever-origin",
    "lever-source", "trackingid", "trk", "fbclid", "gclid", "msclkid",
    "originalsubdomain", "position", "pageNum", "searchId", "clickId"
}

def canonicalize_url(url: Optional[str]) -> str:
    """
    Normalizes a job or application URL by stripping tracking parameters,
    normalizing scheme, lowercasing domain, and removing trailing slashes.
    """
    if not url or not isinstance(url, str):
        return ""

    url_str = url.strip()
    if not url_str:
        return ""

    try:
        parsed = urllib.parse.urlsplit(url_str)
        # Default scheme to https if missing
        scheme = parsed.scheme.lower() if parsed.scheme else "https"
        netloc = parsed.netloc.lower()

        # Remove default ports
        if netloc.endswith(":443") and scheme == "https":
            netloc = netloc[:-4]
        elif netloc.endswith(":80") and scheme == "http":
            netloc = netloc[:-3]

        # Normalize path
        path = parsed.path
        if path.endswith("/") and len(path) > 1:
            path = path[:-1]

        # Filter out tracking query parameters
        clean_query_pairs = []
        if parsed.query:
            query_pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
            for k, v in query_pairs:
                if k.lower() not in TRACKING_PARAMS:
                    clean_query_pairs.append((k, v))

        new_query = urllib.parse.urlencode(sorted(clean_query_pairs))
        # Drop fragment anchors like #apply or #top
        return urllib.parse.urlunsplit((scheme, netloc, path, new_query, ""))
    except Exception:
        return url_str.strip()

def is_valid_url(url: Optional[str]) -> bool:
    """Returns True if the URL is non-empty and has a valid web scheme and network location."""
    if not url or not isinstance(url, str):
        return False
    try:
        parsed = urllib.parse.urlsplit(url.strip())
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except Exception:
        return False
