"""Granular 5-category permission manager with one-time sensitive action confirmations."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from backend.config import settings
from backend.schemas.actions import ActionType, PermissionCategory

ACTION_PERMISSION_MAP: Dict[ActionType, PermissionCategory | None] = {
    ActionType.RESPOND_ONLY: None,
    ActionType.CLARIFY: None,
    ActionType.STOP_LISTENING: None,
    ActionType.MEMORY_SAVE: None,
    ActionType.MEMORY_SEARCH: None,
    ActionType.MEMORY_DELETE: None,
    ActionType.LAUNCH_APPLICATION: PermissionCategory.COMPUTER_CONTROL,
    ActionType.NAVIGATE_SETTINGS: PermissionCategory.COMPUTER_CONTROL,
    ActionType.WINDOW_CONTROL: PermissionCategory.COMPUTER_CONTROL,
    ActionType.TAKE_SCREENSHOT: PermissionCategory.COMPUTER_CONTROL,
    ActionType.OPEN_FILE: PermissionCategory.FILE_ACCESS,
    ActionType.OPEN_FOLDER: PermissionCategory.FILE_ACCESS,
    ActionType.OPEN_IN_EDITOR: PermissionCategory.DEVELOPER_TOOLS,
    ActionType.SEARCH_FILES: PermissionCategory.FILE_ACCESS,
    ActionType.FILE_COPY: PermissionCategory.FILE_ACCESS,
    ActionType.FILE_MOVE: PermissionCategory.FILE_ACCESS,
    ActionType.FILE_RENAME: PermissionCategory.FILE_ACCESS,
    ActionType.FILE_CREATE_FOLDER: PermissionCategory.FILE_ACCESS,
    ActionType.FILE_DELETE: PermissionCategory.FILE_ACCESS,
    ActionType.READ_DOCUMENT: PermissionCategory.FILE_ACCESS,
    ActionType.CONVERT_DOCUMENT: PermissionCategory.FILE_ACCESS,
    ActionType.OPEN_WEBSITE: PermissionCategory.BROWSER_AUTOMATION,
    ActionType.SEARCH_WEB: PermissionCategory.BROWSER_AUTOMATION,
    ActionType.BROWSER_ACTION: PermissionCategory.BROWSER_AUTOMATION,
    ActionType.GITHUB_PUSH: PermissionCategory.DEVELOPER_TOOLS,
    ActionType.GITHUB_CREATE_REPO: PermissionCategory.DEVELOPER_TOOLS,
    ActionType.GITHUB_DELETE_REPO: PermissionCategory.DEVELOPER_TOOLS,
    ActionType.COPY_SELECTED_TEXT: PermissionCategory.COMPUTER_CONTROL,
    ActionType.OPEN_CHROME_TAB: PermissionCategory.BROWSER_AUTOMATION,
    ActionType.OPEN_WHATSAPP: PermissionCategory.BROWSER_AUTOMATION,
    ActionType.MONITOR_SYSTEM: PermissionCategory.SYSTEM_MONITORING,
    ActionType.LIST_PROCESSES: PermissionCategory.SYSTEM_MONITORING,
    ActionType.KILL_PROCESS: PermissionCategory.SYSTEM_MONITORING,
    ActionType.DEVELOPER_ACTION: PermissionCategory.DEVELOPER_TOOLS,
}

DEFAULT_PERMISSIONS: Dict[PermissionCategory, Dict[str, Any]] = {
    PermissionCategory.COMPUTER_CONTROL: {
        "label": "Computer Control",
        "description": "Launch applications, navigate Windows Settings, manage windows, and take screenshots.",
        "granted": True,
        "scope": "standard",
        "ask_for_sensitive": True,
    },
    PermissionCategory.FILE_ACCESS: {
        "label": "File Access",
        "description": "Search, open, read, copy, move, rename, and convert accessible files and folders.",
        "granted": True,
        "scope": "user_accessible_paths",
        "ask_for_sensitive": True,
    },
    PermissionCategory.BROWSER_AUTOMATION: {
        "label": "Browser Automation",
        "description": "Open websites, search Google, navigate tabs, and read page content.",
        "granted": True,
        "scope": "standard_navigation",
        "ask_for_sensitive": True,
    },
    PermissionCategory.DEVELOPER_TOOLS: {
        "label": "Developer Tools",
        "description": "Discover installed languages/editors, open projects, and run allowlisted build commands.",
        "granted": True,
        "scope": "allowlisted_commands",
        "ask_for_sensitive": True,
    },
    PermissionCategory.SYSTEM_MONITORING: {
        "label": "System Monitoring",
        "description": "Read real-time CPU, RAM, storage, battery, network, and process metrics.",
        "granted": True,
        "scope": "read_only",
        "ask_for_sensitive": True,
    },
}

SENSITIVE_ACTIONS = {
    ActionType.FILE_DELETE,
    ActionType.KILL_PROCESS,
    ActionType.MEMORY_DELETE,
    ActionType.GITHUB_PUSH,
    ActionType.GITHUB_CREATE_REPO,
    ActionType.GITHUB_DELETE_REPO,
    ActionType.OPEN_WHATSAPP,
}


class PermissionManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.db_path = settings.storage_dir / "sentinel.db"
        self._pending: Dict[str, Dict[str, Any]] = {}
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS permissions (
                    category TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    description TEXT NOT NULL,
                    granted INTEGER NOT NULL DEFAULT 1,
                    scope TEXT NOT NULL DEFAULT 'standard',
                    ask_for_sensitive INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                )
                """
            )
            now = datetime.now(timezone.utc).isoformat()
            for cat, meta in DEFAULT_PERMISSIONS.items():
                conn.execute(
                    """
                    INSERT OR IGNORE INTO permissions (category, label, description, granted, scope, ask_for_sensitive, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cat.value,
                        meta["label"],
                        meta["description"],
                        1 if meta["granted"] else 0,
                        meta["scope"],
                        1 if meta["ask_for_sensitive"] else 0,
                        now,
                    ),
                )
            conn.commit()

    def list_permissions(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM permissions ORDER BY category").fetchall()
        return [
            {
                "category": r["category"],
                "label": r["label"],
                "description": r["description"],
                "granted": bool(r["granted"]),
                "scope": r["scope"],
                "ask_for_sensitive": bool(r["ask_for_sensitive"]),
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def get_permission(self, category: PermissionCategory) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM permissions WHERE category = ?", (category.value,)).fetchone()
        if not row:
            raise KeyError(f"Unknown permission category: {category.value}")
        return {
            "category": row["category"],
            "label": row["label"],
            "description": row["description"],
            "granted": bool(row["granted"]),
            "scope": row["scope"],
            "ask_for_sensitive": bool(row["ask_for_sensitive"]),
            "updated_at": row["updated_at"],
        }

    def update_permission(
        self,
        category: PermissionCategory,
        *,
        granted: bool,
        scope: str = "standard",
        ask_for_sensitive: bool = True,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE permissions
                SET granted = ?, scope = ?, ask_for_sensitive = ?, updated_at = ?
                WHERE category = ?
                """,
                (1 if granted else 0, scope, 1 if ask_for_sensitive else 0, now, category.value),
            )
            conn.commit()
        return self.get_permission(category)

    def check_action(self, action_type: ActionType) -> tuple[bool, str]:
        cat = ACTION_PERMISSION_MAP.get(action_type)
        if cat is None:
            return True, ""
        perm = self.get_permission(cat)
        if not perm["granted"]:
            return False, f"Permission '{perm['label']}' is currently disabled. Enable it in Devices & Permissions."
        return True, ""

    def requires_confirmation(self, action_type: ActionType, explicitly_flagged: bool = False) -> bool:
        if action_type in SENSITIVE_ACTIONS or explicitly_flagged:
            return True
        return False

    def create_confirmation(
        self,
        *,
        action_type: str,
        summary: str,
        parameters: Dict[str, Any],
        category: str,
        ttl_seconds: int = 300,
    ) -> Dict[str, Any]:
        cid = secrets.token_urlsafe(16)
        now_ts = time.time()
        record = {
            "confirmation_id": cid,
            "action_type": action_type,
            "category": category,
            "summary": summary,
            "parameters": parameters,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": now_ts + ttl_seconds,
            "status": "pending",
        }
        with self._lock:
            self._prune_expired_locked(now_ts)
            self._pending[cid] = record
        return {k: v for k, v in record.items() if k != "expires_at"}

    def _prune_expired_locked(self, now_ts: float) -> None:
        expired = [k for k, v in self._pending.items() if v.get("expires_at", 0) < now_ts]
        for k in expired:
            self._pending.pop(k, None)

    def pop_confirmation(self, confirmation_id: str) -> Optional[Dict[str, Any]]:
        now_ts = time.time()
        with self._lock:
            self._prune_expired_locked(now_ts)
            rec = self._pending.pop(confirmation_id, None)
            if rec and rec.get("expires_at", 0) < now_ts:
                return None
            return rec

    def list_pending(self) -> List[Dict[str, Any]]:
        now_ts = time.time()
        with self._lock:
            self._prune_expired_locked(now_ts)
            return [{k: v for k, v in r.items() if k != "expires_at"} for r in self._pending.values()]

    @staticmethod
    def create_companion_approval_header(action_type: str, target: str) -> str:
        """Create a short-lived HMAC approval token proving human confirmation occurred."""
        ts = str(int(time.time()))
        msg = f"{action_type}:{target}:{ts}".encode("utf-8")
        sig = hmac.new(settings.companion_token.encode("utf-8"), msg, hashlib.sha256).hexdigest()
        return f"{ts}.{sig}"


permission_manager = PermissionManager()
