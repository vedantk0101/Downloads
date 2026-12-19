"""Independent security, path/SSRF validation, permission, and approval checks for Windows Companion."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import re
import socket
import sqlite3
import time
from pathlib import Path
from typing import List, Set
from urllib.parse import urlparse

from fastapi import HTTPException, status

from companion.config import companion_settings


class CompanionSecurityError(ValueError):
    """Raised when a Windows Companion request violates security policy."""


_BLOCKED_SYSTEM_PATHS = {
    "windows\\system32",
    "windows\\syswow64",
    "\\windows\\",
    "\\program files",
    "\\programdata\\",
    "system volume information",
    "$recycle.bin",
    "\\appdata\\",
    "\\.ssh\\",
    "\\.gnupg\\",
    "\\.aws\\",
}

_BLOCKED_SENSITIVE_FILENAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    "auth_token.txt",
    "companion_token.txt",
    ".git-credentials",
    "id_rsa",
    "id_ed25519",
}

_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
    "0.0.0.0",
    "::1",
    "::",
}

_SHELL_INJECTION_PATTERNS = [
    re.compile(r"[;&|`$]"),
    re.compile(r"\$\("),
    re.compile(
        r"\b(rm\s+-rf|del\s+/f\s+/s|format\s+[a-z]:|rd\s+/s\s+/q|powershell\s+-enc|invoke-expression|iex\s)\b",
        re.IGNORECASE,
    ),
]


def _is_within(target: Path, root: Path) -> bool:
    try:
        target.relative_to(root)
        return True
    except ValueError:
        return False


def get_companion_allowed_roots() -> List[Path]:
    roots = [Path.home(), companion_settings.project_root, companion_settings.storage_dir]
    extra_csv = os.getenv("SENTINEL_ALLOWED_ROOTS", "")
    for item in extra_csv.split(","):
        if item.strip():
            roots.append(Path(item.strip()).expanduser())
    unique: List[Path] = []
    seen: Set[str] = set()
    for r in roots:
        try:
            resolved = r.resolve()
        except OSError:
            continue
        key = str(resolved).lower()
        if key not in seen:
            seen.add(key)
            unique.append(resolved)
    return unique


def validate_companion_path(raw_path: str, *, allow_nonexistent: bool = False) -> Path:
    """Independently validate filesystem paths inside the Windows Companion."""
    if not raw_path or not isinstance(raw_path, str):
        raise CompanionSecurityError("File path is required.")
    if "\x00" in raw_path:
        raise CompanionSecurityError("Invalid null byte in file path.")
    if len(raw_path) > 1024:
        raise CompanionSecurityError("File path exceeds maximum allowed length.")
    if raw_path.startswith("\\\\") or raw_path.startswith("//"):
        raise CompanionSecurityError("UNC and Windows device paths are not allowed.")
    if not Path(raw_path).is_absolute() and ".." in Path(raw_path).parts:
        raise CompanionSecurityError("Path traversal sequence ('..') is not allowed.")

    try:
        expanded = Path(os.path.expandvars(raw_path)).expanduser()
        resolved = expanded.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise CompanionSecurityError(f"Invalid file path: {exc}") from exc

    lower_str = str(resolved).lower()
    for blocked in _BLOCKED_SYSTEM_PATHS:
        if blocked in lower_str:
            raise CompanionSecurityError("Access to protected system or credential directory is blocked.")

    name_lower = resolved.name.lower()
    if name_lower in _BLOCKED_SENSITIVE_FILENAMES or (name_lower.startswith(".env.") and name_lower != ".env.example"):
        raise CompanionSecurityError(f"Access to sensitive file '{resolved.name}' is blocked.")

    allowed = get_companion_allowed_roots()
    if not allowed or not any(_is_within(resolved, root) for root in allowed):
        raise CompanionSecurityError("Path is outside allowed directories.")

    if not allow_nonexistent and not resolved.exists():
        raise CompanionSecurityError(f"Path does not exist: {resolved}")

    return resolved


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_companion_url(raw_url: str, *, allow_chrome_newtab: bool = False) -> str:
    """Independently block localhost, private networks, and cloud metadata endpoints."""
    if not raw_url or not isinstance(raw_url, str):
        raise CompanionSecurityError("URL is required.")
    candidate = raw_url.strip()
    if any(ch in candidate for ch in ("\r", "\n", "\x00")):
        raise CompanionSecurityError("Invalid control character in URL.")
    if allow_chrome_newtab and candidate == "chrome://newtab/":
        return candidate
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://", candidate):
        candidate = "https://" + candidate
    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise CompanionSecurityError(f"Unsupported URL scheme: {parsed.scheme}")
    if parsed.username or parsed.password:
        raise CompanionSecurityError("URLs with embedded credentials are not allowed.")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise CompanionSecurityError(f"Invalid URL host: {parsed.netloc}")
    if host in _BLOCKED_HOSTNAMES or host.endswith(".localhost") or host.endswith(".local") or host.endswith(".internal"):
        raise CompanionSecurityError(f"Access to internal/localhost host '{host}' is blocked.")
    if _is_blocked_ip(host):
        raise CompanionSecurityError(f"Access to private, loopback, or metadata IP '{host}' is blocked.")
    if "." not in host:
        raise CompanionSecurityError(f"Invalid URL host: {parsed.netloc}")
    try:
        for info in socket.getaddrinfo(host, None):
            resolved_ip = info[4][0]
            if _is_blocked_ip(resolved_ip):
                raise CompanionSecurityError(f"Host '{host}' resolves to blocked internal IP '{resolved_ip}'.")
    except socket.gaierror:
        pass
    return candidate


def detect_shell_injection(text: str) -> bool:
    return any(p.search(text) for p in _SHELL_INJECTION_PATTERNS)


def check_companion_permission(category: str) -> None:
    """Independently verify permission category in shared sentinel.db when available."""
    db_path = companion_settings.storage_dir / "sentinel.db"
    if not db_path.exists():
        return
    try:
        with sqlite3.connect(db_path) as conn:
            row = conn.execute("SELECT granted, label FROM permissions WHERE category = ?", (category,)).fetchone()
        if row is not None and not bool(row[0]):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission '{row[1]}' is disabled.",
            )
    except HTTPException:
        raise
    except Exception:
        pass


def verify_companion_approval(action_type: str, target: str, approval_header: str | None, max_age_seconds: int = 300) -> None:
    """Require a valid server-issued HMAC approval header for destructive/sensitive operations."""
    if not approval_header or "." not in approval_header:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Explicit server-side human approval is required for {action_type}.",
        )
    ts_str, sig = approval_header.split(".", 1)
    try:
        ts = int(ts_str)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid approval token.") from exc
    if abs(int(time.time()) - ts) > max_age_seconds:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Approval token expired.")
    msg = f"{action_type}:{target}:{ts}".encode("utf-8")
    expected = hmac.new(companion_settings.token.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid approval signature.")


def is_companion_stopped() -> bool:
    state_path = companion_settings.storage_dir / "emergency_stop.json"
    if not state_path.exists():
        return False
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return bool(data.get("stopped", False))
    except Exception:
        return False


def set_companion_stopped(stopped: bool, reason: str = "") -> None:
    state_path = companion_settings.storage_dir / "emergency_stop.json"
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps({"stopped": stopped, "reason": reason}), encoding="utf-8")
    except Exception:
        pass
