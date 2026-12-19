"""Security validator: path traversal prevention, URL validation, safe command allowlist."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable, List, Set, Tuple
from urllib.parse import urlparse

from backend.config import settings

_BLOCKED_SYSTEM_PATHS = {
    "windows\\system32\\config",
    "system volume information",
    "$recycle.bin",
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
    """Return all user-accessible roots allowed for file operations."""
    roots: List[Path] = []
    home = Path.home()
    roots.append(home)
    for extra in settings.extra_allowed_roots:
        p = Path(extra).expanduser()
        if p.exists():
            roots.append(p)
    roots.append(settings.project_root)
    roots.append(settings.storage_dir)

    # Also allow mounted logical drives on Windows when searching/opening files explicitly
    if os.name == "nt":
        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            drive = Path(f"{letter}:\\")
            if drive.exists():
                roots.append(drive)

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
    """Validate and normalize a file path against traversal and protected system dirs."""
    if not raw_path or not isinstance(raw_path, str):
        raise SecurityValidationError("File path is required.")
    if "\x00" in raw_path:
        raise SecurityValidationError("Invalid null byte in file path.")
    if len(raw_path) > 1024:
        raise SecurityValidationError("File path exceeds maximum allowed length.")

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
            raise SecurityValidationError("Access to protected Windows system directory is blocked.")

    if write_operation:
        # Restrict destructive/write operations to user home, project root, storage, or explicitly configured roots
        write_roots = [Path.home().resolve(), settings.project_root.resolve(), settings.storage_dir.resolve()]
        for extra in settings.extra_allowed_roots:
            try:
                write_roots.append(Path(extra).expanduser().resolve())
            except OSError:
                continue
        if not any(_is_within(resolved, root) for root in write_roots):
            # Allow non-Windows system paths on user data drives (not C:\Windows or C:\Program Files)
            if any(p in lower_str for p in ("\\windows\\", "\\program files", "\\programdata\\")):
                raise SecurityValidationError("Modifying Windows or Program Files directories is blocked.")
    else:
        allowed = get_allowed_roots()
        if allowed and not any(_is_within(resolved, root) for root in allowed):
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


def validate_url(raw_url: str) -> str:
    """Ensure URL uses http or https scheme and has a valid host."""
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
    if not parsed.netloc or "." not in parsed.netloc and parsed.hostname not in {"localhost", "127.0.0.1"}:
        raise SecurityValidationError(f"Invalid URL host: {parsed.netloc}")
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
