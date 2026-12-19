"""Persistent audit log and emergency stop controller."""

from __future__ import annotations

import asyncio
import json
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Set

from backend.config import settings
from backend.security.auth import redact_obj, redact_secrets


class AuditLogger:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.log_path = settings.storage_dir / "audit_log.jsonl"

    def record(
        self,
        *,
        event_type: str,
        category: str,
        status: str,
        summary: str,
        details: Dict[str, Any] | None = None,
        source: str = "system",
    ) -> Dict[str, Any]:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "category": category,
            "status": status,
            "source": source,
            "summary": redact_secrets(summary),
            "details": redact_obj(details or {}),
        }
        line = json.dumps(entry, ensure_ascii=False)
        with self._lock:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        return entry

    def recent(self, limit: int = 100) -> List[Dict[str, Any]]:
        if not self.log_path.exists():
            return []
        with self._lock:
            lines = self.log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        out: List[Dict[str, Any]] = []
        for raw in reversed(lines[-limit:]):
            try:
                out.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
        return out


class EmergencyStopController:
    """Global stop flag and asyncio task registry for immediate automation cancellation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stopped = False
        self._triggered_at: str | None = None
        self._reason: str = ""
        self._active_tasks: Set[asyncio.Task[Any]] = set()

    @property
    def is_stopped(self) -> bool:
        with self._lock:
            return self._stopped

    def register_task(self, task: asyncio.Task[Any]) -> None:
        with self._lock:
            self._active_tasks.add(task)
        task.add_done_callback(self._discard_task)

    def _discard_task(self, task: asyncio.Task[Any]) -> None:
        with self._lock:
            self._active_tasks.discard(task)

    def trigger(self, reason: str = "User triggered emergency stop") -> Dict[str, Any]:
        cancelled_count = 0
        with self._lock:
            self._stopped = True
            self._triggered_at = datetime.now(timezone.utc).isoformat()
            self._reason = reason
            for task in list(self._active_tasks):
                if not task.done():
                    task.cancel()
                    cancelled_count += 1
        return self.status() | {"cancelled_tasks": cancelled_count}

    def reset(self) -> Dict[str, Any]:
        with self._lock:
            self._stopped = False
            self._triggered_at = None
            self._reason = ""
        return self.status()

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "stopped": self._stopped,
                "triggered_at": self._triggered_at,
                "reason": self._reason,
                "active_tasks": sum(1 for t in self._active_tasks if not t.done()),
            }


audit_logger = AuditLogger()
emergency_stop = EmergencyStopController()
