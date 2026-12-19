"""Local Windows Companion configuration."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
if ENV_FILE.exists():
    load_dotenv(ENV_FILE, override=False)


def _load_or_create_token(env_value: str, storage_dir: Path, filename: str) -> str:
    if env_value.strip():
        return env_value.strip()
    storage_dir.mkdir(parents=True, exist_ok=True)
    p = storage_dir / filename
    if p.exists():
        val = p.read_text(encoding="utf-8").strip()
        if val:
            return val
    val = secrets.token_urlsafe(32)
    p.write_text(val, encoding="utf-8")
    return val


@dataclass
class CompanionSettings:
    project_root: Path = PROJECT_ROOT
    storage_dir: Path = field(default_factory=lambda: PROJECT_ROOT / os.getenv("SENTINEL_STORAGE_DIR", "storage"))
    host: str = field(default_factory=lambda: os.getenv("SENTINEL_COMPANION_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.getenv("SENTINEL_COMPANION_PORT", "8765")))
    headless_browser: bool = field(
        default_factory=lambda: os.getenv("SENTINEL_BROWSER_HEADLESS", "false").lower() in {"1", "true", "yes"}
    )
    token: str = ""

    def __post_init__(self) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        (self.storage_dir / "screenshots").mkdir(parents=True, exist_ok=True)
        self.token = _load_or_create_token(
            os.getenv("SENTINEL_COMPANION_TOKEN", ""), self.storage_dir, "companion_token.txt"
        )


companion_settings = CompanionSettings()
