from __future__ import annotations

import re
from typing import Any

MAX_ERROR_CHARS = 32_768
REDACTED = "[REDACTED]"

_PRIVATE_KEY = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?"
    r"-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    re.DOTALL,
)
_BEARER = re.compile(r"(?i)\b(Bearer\s+)[A-Za-z0-9._~+/=-]{8,}")
_NAMED_SECRET = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|"
    r"client[_-]?secret|password|passwd|pwd|secret|token|private[_-]?key)"
    r"(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_GITHUB = re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{16,}\b")
_OPENAI = re.compile(r"\bsk-[A-Za-z0-9_-]{15,}\b")
_STRIPE = re.compile(r"\b[sr]k_(?:live|test)_[A-Za-z0-9]{12,}\b")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\b")
_URL_CREDENTIALS = re.compile(r"\b([a-z][a-z0-9+.-]*://)[^\s/@:]+:[^\s/@]+@", re.IGNORECASE)


def redact_text(value: str) -> str:
    """Redact common credential shapes. This is defense-in-depth, not full DLP."""
    text = value[:MAX_ERROR_CHARS]
    text = _PRIVATE_KEY.sub(REDACTED, text)
    text = _BEARER.sub(rf"\1{REDACTED}", text)
    text = _NAMED_SECRET.sub(lambda match: f"{match.group(1)}{match.group(2)}{REDACTED}", text)
    text = _GITHUB.sub(REDACTED, text)
    text = _OPENAI.sub(REDACTED, text)
    text = _STRIPE.sub(REDACTED, text)
    text = _JWT.sub(REDACTED, text)
    return _URL_CREDENTIALS.sub(rf"\1{REDACTED}@", text)


def redact_json(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, list):
        return [redact_json(item) for item in value]
    if isinstance(value, dict):
        return {
            redact_text(key) if isinstance(key, str) else key: redact_json(item)
            for key, item in value.items()
        }
    return value
