"""Security validator: path traversal prevention, URL validation, safe command allowlist."""

from __future__ import annotations

import ipaddress
import os
import re
import socket
from pathlib import Path
from typing import Iterable, List, Set, Tuple
from urllib.parse import urlparse

from backend.config import settings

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

_SHELL_INJECTION_PATTERNS = [
    re.compile(r"[;&|`$]"),
    re.compile(r"\$\("),
    re.compile(r"\b(rm\s+-rf|del\s+/f\s+/s|format\s+[a-z]:|rd\s+/s\s+/q|powershell\s+-enc|invoke-expression|iex\s)\b", re.IGNORECASE),
]

_ALLOWED_URL_SCHEMES = {"http", "https"}

# Allowlisted developer commands (never execute arbitrary AI-generated shell strings)
ALLOWED_DEV_COMMANDS = {
    "python_version": {"label": "Check Python version", "cmd": ["python", "--version"], "requires_confirm": False},
    "node_version": {"label": "Check Node.js version", "cmd": ["node", "--version"], "requires_confirm": False},
    "npm_version": {"label": "Check npm version", "cmd": ["npm", "--version"], "requires_confirm": False},
    "git_status": {"label": "Git status", "cmd": ["git", "status", "--short"], "requires_confirm": False},
    "git_log": {"label": "Git recent commits", "cmd": ["git", "log", "-n", "10", "--oneline"], "requires_confirm": False},
    "pip_list": {"label": "List Python packages", "cmd": ["python", "-m", "pip", "list"], "requires_confirm": False},
    "pytest": {"label": "Run pytest suite", "cmd": ["python", "-m", "pytest"], "requires_confirm": False},
    "npm_build": {"label": "Build frontend (npm run build)", "cmd": ["npm", "run", "build"], "requires_confirm": False},
    "npm_test": {"label": "Run npm test", "cmd": ["npm", "test"], "requires_confirm": False},
    "npm_install": {"label": "Install npm dependencies", "cmd": ["npm", "install"], "requires_confirm": True},
    "pip_install": {"label": "Install Python requirements", "cmd": ["python", "-m", "pip", "install", "-r", "requirements.txt"], "requires_confirm": True},
}


class SecurityValidationError(ValueError):
    """Raised when an action violates security policy."""


def get_allowed_roots() -> List[Path]:
    """Return user-accessible roots allowed for file operations (strictly confined)."""
    roots: List[Path] = []
    roots.append(Path.home())
    for extra in settings.extra_allowed_roots:
        p = Path(extra).expanduser()
        if p.exists():
            roots.append(p)
    roots.append(settings.project_root)
    roots.append(settings.storage_dir)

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


def validate_file_path(raw_path: str, *, allow_nonexistent: bool = False, write_operation: bool = False) -> Path:
    """Validate and normalize a file path against traversal, UNC/device paths, and protected dirs."""
    if not raw_path or not isinstance(raw_path, str):
        raise SecurityValidationError("File path is required.")
    if "\x00" in raw_path:
        raise SecurityValidationError("Invalid null byte in file path.")
    if len(raw_path) > 1024:
        raise SecurityValidationError("File path exceeds maximum allowed length.")
    if raw_path.startswith("\\\\") or raw_path.startswith("//"):
        raise SecurityValidationError("UNC and Windows device paths are not allowed.")

    # Reject raw traversal segments inside relative inputs
    if not Path(raw_path).is_absolute() and ".." in Path(raw_path).parts:
        raise SecurityValidationError("Path traversal sequence ('..') is not allowed.")

    try:
        expanded = Path(os.path.expandvars(raw_path)).expanduser()
        resolved = expanded.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise SecurityValidationError(f"Invalid file path: {exc}") from exc

    lower_str = str(resolved).lower()
    for blocked in _BLOCKED_SYSTEM_PATHS:
        if blocked in lower_str:
            raise SecurityValidationError("Access to protected system or credential directory is blocked.")

    name_lower = resolved.name.lower()
    if name_lower in _BLOCKED_SENSITIVE_FILENAMES or (name_lower.startswith(".env.") and name_lower != ".env.example"):
        raise SecurityValidationError(f"Access to sensitive file '{resolved.name}' is blocked.")

    if write_operation:
        write_roots = [Path.home().resolve(), settings.project_root.resolve(), settings.storage_dir.resolve()]
        for extra in settings.extra_allowed_roots:
            try:
                write_roots.append(Path(extra).expanduser().resolve())
            except OSError:
                continue
        if not any(_is_within(resolved, root) for root in write_roots):
            raise SecurityValidationError("Write operation is outside allowed directories.")
    else:
        allowed = get_allowed_roots()
        if not allowed or not any(_is_within(resolved, root) for root in allowed):
            raise SecurityValidationError("Path is outside allowed accessible directories.")

    if not allow_nonexistent and not resolved.exists():
        raise SecurityValidationError(f"Path does not exist: {resolved}")

    return resolved


def _is_within(target: Path, root: Path) -> bool:
    try:
        target.relative_to(root)
        return True
    except ValueError:
        return False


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


def validate_url(raw_url: str) -> str:
    """Ensure URL uses http/https and does not target localhost, private networks, or cloud metadata."""
    if not raw_url or not isinstance(raw_url, str):
        raise SecurityValidationError("URL is required.")
    candidate = raw_url.strip()
    if any(ch in candidate for ch in ("\r", "\n", "\x00")):
        raise SecurityValidationError("Invalid control character in URL.")
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://", candidate):
        candidate = "https://" + candidate
    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in _ALLOWED_URL_SCHEMES:
        raise SecurityValidationError(f"Disallowed URL scheme: {parsed.scheme}")
    if parsed.username or parsed.password:
        raise SecurityValidationError("URLs with embedded credentials are not allowed.")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise SecurityValidationError(f"Invalid URL host: {parsed.netloc}")
    if host in _BLOCKED_HOSTNAMES or host.endswith(".localhost") or host.endswith(".local") or host.endswith(".internal"):
        raise SecurityValidationError(f"Access to internal/localhost host '{host}' is blocked.")
    if _is_blocked_ip(host):
        raise SecurityValidationError(f"Access to private, loopback, or metadata IP '{host}' is blocked.")
    if "." not in host:
        raise SecurityValidationError(f"Invalid URL host: {parsed.netloc}")
    try:
        addr_info = socket.getaddrinfo(host, None)
        for info in addr_info:
            resolved_ip = info[4][0]
            if _is_blocked_ip(resolved_ip):
                raise SecurityValidationError(f"Host '{host}' resolves to blocked internal IP '{resolved_ip}'.")
    except socket.gaierror:
        # Offline / unresolvable hostname: allow if syntactically public domain (not IP/internal)
        pass
    return candidate


def validate_safe_text_arg(value: str, field_name: str = "input", max_len: int = 200) -> str:
    if not isinstance(value, str):
        raise SecurityValidationError(f"{field_name} must be text.")
    cleaned = value.strip()
    if not cleaned:
        raise SecurityValidationError(f"{field_name} cannot be empty.")
    if len(cleaned) > max_len:
        raise SecurityValidationError(f"{field_name} exceeds maximum length ({max_len}).")
    if "\x00" in cleaned:
        raise SecurityValidationError(f"Invalid null byte in {field_name}.")
    return cleaned


def detect_shell_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in _SHELL_INJECTION_PATTERNS)


def validate_dev_command(command_key: str, extra_args: Iterable[str] = ()) -> Tuple[List[str], bool, str]:
    spec = ALLOWED_DEV_COMMANDS.get(command_key)
    if not spec:
        raise SecurityValidationError(
            f"Command '{command_key}' is not in SENTINEL's validated developer command allowlist."
        )
    safe_args: List[str] = []
    for arg in extra_args:
        a = str(arg).strip()
        if not a:
            continue
        if len(a) > 120 or detect_shell_injection(a):
            raise SecurityValidationError(f"Rejected unsafe command argument: {a}")
        if not re.match(r"^[A-Za-z0-9._:/\-+=]+$", a):
            raise SecurityValidationError(f"Argument contains disallowed characters: {a}")
        safe_args.append(a)
    return list(spec["cmd"]) + safe_args, bool(spec["requires_confirm"]), str(spec["label"])
