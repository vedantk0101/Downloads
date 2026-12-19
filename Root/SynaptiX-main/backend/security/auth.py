"""Authentication and secret-redaction helpers."""

from __future__ import annotations

import hmac
import re
from typing import Any

from fastapi import Header, HTTPException, Request, status

from backend.config import settings

_SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9_\-]{12,})"),
    re.compile(r"(gsk_[A-Za-z0-9_\-]{12,})"),
    re.compile(r"(gh[pousr]_[A-Za-z0-9_]{16,})"),
    re.compile(r"(github_pat_[A-Za-z0-9_]{20,})"),
    re.compile(r"((?:AKIA|ASIA)[0-9A-Z]{16})"),
    re.compile(r"(eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,})"),
    re.compile(r"(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----)"),
    re.compile(r"(https?://[^:\s/@]+:)([^@\s/]+)(@)"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.]{16,}", re.IGNORECASE),
    re.compile(r"((?:api[_-]?key|token|password|secret)\s*[=:]\s*['\"]?)([^'\"\s,;]{8,})", re.IGNORECASE),
]


def redact_secrets(text: str) -> str:
    """Mask API keys, bearer tokens, and passwords in logs or error messages."""
    if not text:
        return text
    out = str(text)
    if settings.groq_api_key and len(settings.groq_api_key) >= 6:
        out = out.replace(settings.groq_api_key, "[REDACTED_GROQ_KEY]")
    if settings.api_token and len(settings.api_token) >= 6:
        out = out.replace(settings.api_token, "[REDACTED_API_TOKEN]")
    if settings.companion_token and len(settings.companion_token) >= 6:
        out = out.replace(settings.companion_token, "[REDACTED_COMPANION_TOKEN]")
    out = _SECRET_PATTERNS[0].sub("[REDACTED_KEY]", out)
    out = _SECRET_PATTERNS[1].sub("[REDACTED_GROQ_KEY]", out)
    out = _SECRET_PATTERNS[2].sub("[REDACTED_GITHUB_TOKEN]", out)
    out = _SECRET_PATTERNS[3].sub("[REDACTED_GITHUB_PAT]", out)
    out = _SECRET_PATTERNS[4].sub("[REDACTED_AWS_KEY]", out)
    out = _SECRET_PATTERNS[5].sub("[REDACTED_JWT]", out)
    out = _SECRET_PATTERNS[6].sub("[REDACTED_PRIVATE_KEY]", out)
    out = _SECRET_PATTERNS[7].sub(r"\1[REDACTED]\3", out)
    out = _SECRET_PATTERNS[8].sub(r"\1[REDACTED_TOKEN]", out)
    out = _SECRET_PATTERNS[9].sub(r"\1[REDACTED]", out)
    return out


def redact_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return redact_secrets(obj)
    if isinstance(obj, dict):
        sanitized = {}
        for k, v in obj.items():
            if str(k).lower() in {"api_key", "groq_api_key", "authorization", "token", "password", "secret"}:
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = redact_obj(v)
        return sanitized
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    return obj


async def verify_api_auth(
    request: Request,
    authorization: str | None = Header(default=None),
    x_sentinel_token: str | None = Header(default=None),
) -> bool:
    """Validate API bearer or X-Sentinel-Token header.

    Authentication is required by default, including for localhost/loopback clients.
    """
    client_host = request.client.host if request.client else ""
    is_local = client_host in {"127.0.0.1", "::1", "localhost", "testclient"}

    provided = (x_sentinel_token or "").strip()
    if authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()

    if provided and settings.api_token and hmac.compare_digest(provided, settings.api_token):
        return True

    if not settings.require_auth and is_local:
        return True

    try:
        from backend.security.audit import audit_logger

        audit_logger.record(
            event_type="auth_failed",
            category="security",
            status="denied",
            summary=f"Unauthorized API request to {request.url.path}",
            details={"client_host": client_host, "method": request.method, "path": request.url.path},
            source="api",
        )
    except Exception:
        pass

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required. Provide a valid X-Sentinel-Token or Bearer token.",
    )
