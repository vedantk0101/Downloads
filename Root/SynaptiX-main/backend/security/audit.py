"""Persistent tamper-evident audit log and persistent emergency stop controller."""

from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Set

from backend.config import settings
from backend.security.auth import redact_obj, redact_secrets


class AuditLogger:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.log_path = settings.storage_dir / "audit_log.jsonl"
        self._last_hash = self._load_last_hash()

    def _load_last_hash(self) -> str:
        if not self.log_path.exists():
            return "GENESIS"
        try:
            lines = self.log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
            for raw in reversed(lines):
                if raw.strip():
                    data = json.loads(raw)
                    if "entry_hash" in data:
                        return str(data["entry_hash"])
                    break
        except Exception:
            pass
        return "GENESIS"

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
        with self._lock:
            entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event_type": event_type,
                "category": category,
                "status": status,
                "source": source,
                "summary": redact_secrets(summary),
                "details": redact_obj(details or {}),
                "prev_hash": self._last_hash,
            }
            canonical = json.dumps(entry, sort_keys=True, ensure_ascii=False)
            entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            entry["entry_hash"] = entry_hash
            self._last_hash = entry_hash
            line = json.dumps(entry, ensure_ascii=False)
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
    """Persistent global stop flag and task/process registry for immediate automation cancellation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.state_path = settings.storage_dir / "emergency_stop.json"
        self._stopped = False
        self._triggered_at: str | None = None
        self._reason: str = ""
        self._active_tasks: Set[asyncio.Task[Any]] = set()
        self._active_procs: Set[subprocess.Popen[Any]] = set()
        self._load_state()

    def _load_state(self) -> None:
        if not self.state_path.exists():
            return
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            self._stopped = bool(data.get("stopped", False))
            self._triggered_at = data.get("triggered_at")
            self._reason = str(data.get("reason", ""))
        except Exception:
            pass

    def _persist_state(self) -> None:
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            self.state_path.write_text(
                json.dumps(
                    {
                        "stopped": self._stopped,
                        "triggered_at": self._triggered_at,
                        "reason": self._reason,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass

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

    def register_process(self, proc: subprocess.Popen[Any]) -> None:
        with self._lock:
            self._active_procs.add(proc)

    def unregister_process(self, proc: subprocess.Popen[Any]) -> None:
        with self._lock:
            self._active_procs.discard(proc)

    def trigger(self, reason: str = "User triggered emergency stop") -> Dict[str, Any]:
        cancelled_count = 0
        terminated_procs = 0
        with self._lock:
            self._stopped = True
            self._triggered_at = datetime.now(timezone.utc).isoformat()
            self._reason = reason
            self._persist_state()
            for task in list(self._active_tasks):
                if not task.done():
                    task.cancel()
                    cancelled_count += 1
            for proc in list(self._active_procs):
                if proc.poll() is None:
                    try:
                        proc.terminate()
                        terminated_procs += 1
                    except Exception:
                        pass
        return self.status() | {"cancelled_tasks": cancelled_count, "terminated_processes": terminated_procs}

    def reset(self) -> Dict[str, Any]:
        with self._lock:
            self._stopped = False
            self._triggered_at = None
            self._reason = ""
            self._persist_state()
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
