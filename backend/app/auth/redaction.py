"""Mask secrets in log output and audit details. Stdlib only."""

import logging
import re

_PATTERNS = [
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{16,}\b"),
    re.compile(
        r"(?i)\b(access_token|refresh_token|client_secret|code_verifier|"
        r"token|authorization|password)(\"?\s*[:=]\s*\"?)(Bearer\s+|token\s+)?[^\s&\",;}]+"
    ),
    re.compile(r"(?i)\b(bearer|token)\s+[A-Za-z0-9._\-]{16,}"),
    re.compile(r"(?i)\b(codescout_session|codescout_oauth_state)=[^\s;]+"),
]

MASK = "[REDACTED]"


def mask_secrets(text: str) -> str:
    out = str(text)
    out = _PATTERNS[0].sub(MASK, out)
    out = _PATTERNS[1].sub(MASK, out)
    out = _PATTERNS[2].sub(lambda m: f"{m.group(1)}{m.group(2)}{MASK}", out)
    out = _PATTERNS[3].sub(lambda m: f"{m.group(1)} {MASK}", out)
    out = _PATTERNS[4].sub(lambda m: f"{m.group(1)}={MASK}", out)
    return out


def install_log_redaction() -> None:
    """Redact every log record at creation time, for all loggers."""
    previous = logging.getLogRecordFactory()
    if getattr(previous, "_codescout_redacting", False):
        return

    def factory(*args, **kwargs):
        record = previous(*args, **kwargs)
        try:
            record.msg = mask_secrets(record.getMessage())
            record.args = ()
        except Exception:
            record.msg = MASK
            record.args = ()
        return record

    factory._codescout_redacting = True  # type: ignore[attr-defined]
    logging.setLogRecordFactory(factory)
