"""CSRF defence for cookie-authenticated unsafe requests. Stdlib only.

Requires an allow-listed Origin (or Referer origin) and a custom header that
a cross-site form post cannot set.
"""

from typing import Iterable, Mapping
from urllib.parse import urlsplit

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CSRF_HEADER = "x-requested-with"
CSRF_HEADER_VALUE = "CodeScout"


class CsrfError(Exception):
    pass


def _origin_of(url: str) -> str:
    parts = urlsplit(url)
    if not parts.scheme or not parts.netloc:
        return ""
    return f"{parts.scheme}://{parts.netloc}".lower()


def check_csrf(
    method: str, headers: Mapping[str, str], allowed_origins: Iterable[str]
) -> None:
    if method.upper() in SAFE_METHODS:
        return
    h = {k.lower(): v for k, v in headers.items()}
    allowed = {o.rstrip("/").lower() for o in allowed_origins}

    origin = h.get("origin")
    if origin:
        candidate = origin.rstrip("/").lower()
    else:
        referer = h.get("referer")
        candidate = _origin_of(referer) if referer else ""
    if not candidate or candidate not in allowed:
        raise CsrfError("origin not allowed")

    if h.get(CSRF_HEADER) != CSRF_HEADER_VALUE:
        raise CsrfError("missing CSRF header")
