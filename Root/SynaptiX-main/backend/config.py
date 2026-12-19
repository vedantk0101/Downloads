"""Backend configuration loader for SENTINEL.

Reads environment variables and optional .env file at project root.
Never exposes API keys to the frontend.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

if ENV_FILE.exists():
    load_dotenv(ENV_FILE, override=False)


def _split_csv(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _load_or_create_token(env_value: str, storage_dir: Path, filename: str) -> str:
    if env_value.strip():
        return env_value.strip()
    storage_dir.mkdir(parents=True, exist_ok=True)
    token_path = storage_dir / filename
    if token_path.exists():
        existing = token_path.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    generated = secrets.token_urlsafe(32)
    token_path.write_text(generated, encoding="utf-8")
    return generated


@dataclass
class Settings:
    project_root: Path = PROJECT_ROOT
    storage_dir: Path = field(default_factory=lambda: PROJECT_ROOT / os.getenv("SENTINEL_STORAGE_DIR", "storage"))
    env: str = field(default_factory=lambda: os.getenv("SENTINEL_ENV", "development"))

    # Groq API
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", os.getenv("QWEN_API_KEY", "")).strip())
    groq_base_url: str = field(
        default_factory=lambda: os.getenv(
            "GROQ_BASE_URL", os.getenv("QWEN_BASE_URL", "https://api.groq.com/openai/v1")
        ).rstrip("/")
    )
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", os.getenv("QWEN_MODEL", "openai/gpt-oss-120b")).strip())
    groq_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("GROQ_TIMEOUT_SECONDS", os.getenv("QWEN_TIMEOUT_SECONDS", "60")))
    )
    groq_max_retries: int = field(default_factory=lambda: int(os.getenv("GROQ_MAX_RETRIES", os.getenv("QWEN_MAX_RETRIES", "2"))))

    # Backend server
    backend_host: str = field(default_factory=lambda: os.getenv("SENTINEL_BACKEND_HOST", "127.0.0.1"))
    backend_port: int = field(default_factory=lambda: int(os.getenv("SENTINEL_BACKEND_PORT", "8000")))
    require_auth: bool = field(
        default_factory=lambda: os.getenv("SENTINEL_REQUIRE_AUTH", "true").lower() not in {"0", "false", "no"}
    )
    cors_origins: List[str] = field(
        default_factory=lambda: _split_csv(
            os.getenv(
                "SENTINEL_CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
            )
        )
    )

    # Windows Companion
    companion_url: str = field(
        default_factory=lambda: os.getenv("SENTINEL_COMPANION_URL", "http://127.0.0.1:8765").rstrip("/")
    )
    companion_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("SENTINEL_COMPANION_TIMEOUT_SECONDS", "30"))
    )

    # Extra file roots
    extra_allowed_roots: List[str] = field(
        default_factory=lambda: _split_csv(os.getenv("SENTINEL_ALLOWED_ROOTS", ""))
    )

    # Tokens
    api_token: str = ""
    companion_token: str = ""

    def __post_init__(self) -> None:
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        (self.storage_dir / "screenshots").mkdir(parents=True, exist_ok=True)
        (self.storage_dir / "conversions").mkdir(parents=True, exist_ok=True)
        (self.storage_dir / "uploads").mkdir(parents=True, exist_ok=True)
        self.api_token = _load_or_create_token(
            os.getenv("SENTINEL_API_TOKEN", ""), self.storage_dir, "auth_token.txt"
        )
        self.companion_token = _load_or_create_token(
            os.getenv("SENTINEL_COMPANION_TOKEN", ""), self.storage_dir, "companion_token.txt"
        )

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key and self.groq_base_url and self.groq_model)

    def update_groq_runtime(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        if api_key is not None and api_key.strip():
            self.groq_api_key = api_key.strip()
        if base_url is not None and base_url.strip():
            self.groq_base_url = base_url.strip().rstrip("/")
        if model is not None and model.strip():
            self.groq_model = model.strip()

    def masked_groq_status(self) -> dict:
        key = self.groq_api_key
        masked = f"{key[:4]}...{key[-4:]}" if len(key) >= 10 else ("***" if key else "")
        return {
            "configured": self.groq_configured,
            "base_url": self.groq_base_url,
            "model": self.groq_model,
            "api_key_masked": masked,
            "timeout_seconds": self.groq_timeout_seconds,
            "max_retries": self.groq_max_retries,
        }


settings = Settings()
