"""SQLite persistent storage for conversations, messages, memories, activity logs, and benchmarks."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.config import settings
from backend.security.auth import redact_secrets, redact_obj


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class StorageDB:
    def __init__(self, db_path=None) -> None:
        self.db_path = db_path or (settings.storage_dir / "sentinel.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    context_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    mem_key TEXT NOT NULL UNIQUE,
                    value TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS activity (
                    id TEXT PRIMARY KEY,
                    action_type TEXT NOT NULL,
                    source TEXT NOT NULL,
                    status TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    data_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS benchmarks (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    metrics_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()

    # --- Conversations & Messages ---
    def create_conversation(self, title: str = "New conversation") -> Dict[str, Any]:
        cid = str(uuid.uuid4())
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO conversations (id, title, context_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (cid, title[:200], "{}", now, now),
            )
            conn.commit()
        return {"id": cid, "title": title[:200], "context": {}, "created_at": now, "updated_at": now}

    def list_conversations(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count
                FROM conversations c
                ORDER BY c.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "title": r["title"],
                "context": json.loads(r["context_json"] or "{}"),
                "message_count": r["message_count"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def get_conversation(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "title": row["title"],
            "context": json.loads(row["context_json"] or "{}"),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def update_conversation_context(self, conversation_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        conv = self.get_conversation(conversation_id)
        if not conv:
            conv = self.create_conversation()
            conversation_id = conv["id"]
        ctx = conv["context"]
        ctx.update(updates)
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE conversations SET context_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(ctx, ensure_ascii=False), now, conversation_id),
            )
            conn.commit()
        return ctx

    def update_conversation_title(self, conversation_id: str, title: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title[:200], _now(), conversation_id),
            )
            conn.commit()

    def clear_conversation_context(self, conversation_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE conversations SET context_json = '{}', updated_at = ? WHERE id = ?",
                (_now(), conversation_id),
            )
            conn.commit()

    def delete_conversation(self, conversation_id: str) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            conn.commit()
        return cur.rowcount > 0

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        mid = str(uuid.uuid4())
        now = _now()
        safe_content = redact_secrets(content)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages (id, conversation_id, role, content, metadata_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (mid, conversation_id, role, safe_content, json.dumps(metadata or {}, ensure_ascii=False), now),
            )
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
            conn.commit()
        return {
            "id": mid,
            "conversation_id": conversation_id,
            "role": role,
            "content": safe_content,
            "metadata": metadata or {},
            "created_at": now,
        }

    def get_messages(self, conversation_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "conversation_id": r["conversation_id"],
                "role": r["role"],
                "content": r["content"],
                "metadata": json.loads(r["metadata_json"] or "{}"),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    # --- Memories ---
    def save_memory(
        self, key: str, value: str, category: str = "general", tags: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        now = _now()
        tags_json = json.dumps(tags or [], ensure_ascii=False)
        clean_key = key.strip()
        with self._connect() as conn:
            existing = conn.execute("SELECT id FROM memories WHERE lower(mem_key) = lower(?)", (clean_key,)).fetchone()
            if existing:
                conn.execute(
                    "UPDATE memories SET value = ?, category = ?, tags_json = ?, updated_at = ? WHERE id = ?",
                    (value, category, tags_json, now, existing["id"]),
                )
                mid = existing["id"]
            else:
                mid = str(uuid.uuid4())
                conn.execute(
                    "INSERT INTO memories (id, mem_key, value, category, tags_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (mid, clean_key, value, category, tags_json, now, now),
                )
            conn.commit()
        return self.get_memory(mid) or {}

    def get_memory(self, memory_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
        if not r:
            return None
        return {
            "id": r["id"],
            "key": r["mem_key"],
            "value": r["value"],
            "category": r["category"],
            "tags": json.loads(r["tags_json"] or "[]"),
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }

    def list_memories(self, query: str = "", category: str = "") -> List[Dict[str, Any]]:
        sql = "SELECT * FROM memories WHERE 1=1"
        params: List[Any] = []
        if category:
            sql += " AND lower(category) = lower(?)"
            params.append(category)
        if query:
            sql += " AND (lower(mem_key) LIKE lower(?) OR lower(value) LIKE lower(?) OR lower(tags_json) LIKE lower(?))"
            q = f"%{query}%"
            params.extend([q, q, q])
        sql += " ORDER BY updated_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            {
                "id": r["id"],
                "key": r["mem_key"],
                "value": r["value"],
                "category": r["category"],
                "tags": json.loads(r["tags_json"] or "[]"),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def update_memory(
        self, memory_id: str, *, value: Optional[str] = None, category: Optional[str] = None, tags: Optional[List[str]] = None
    ) -> Optional[Dict[str, Any]]:
        existing = self.get_memory(memory_id)
        if not existing:
            return None
        new_value = value if value is not None else existing["value"]
        new_cat = category if category is not None else existing["category"]
        new_tags = tags if tags is not None else existing["tags"]
        with self._connect() as conn:
            conn.execute(
                "UPDATE memories SET value = ?, category = ?, tags_json = ?, updated_at = ? WHERE id = ?",
                (new_value, new_cat, json.dumps(new_tags, ensure_ascii=False), _now(), memory_id),
            )
            conn.commit()
        return self.get_memory(memory_id)

    def delete_memory(self, memory_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            conn.commit()
        return cur.rowcount > 0

    # --- Activity ---
    def log_activity(
        self,
        *,
        action_type: str,
        status: str,
        summary: str,
        source: str = "workspace",
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        aid = str(uuid.uuid4())
        now = _now()
        safe_summary = redact_secrets(summary)
        safe_data = redact_obj(data or {})
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO activity (id, action_type, source, status, summary, data_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (aid, action_type, source, status, safe_summary, json.dumps(safe_data, ensure_ascii=False), now),
            )
            conn.commit()
        return {
            "id": aid,
            "action_type": action_type,
            "source": source,
            "status": status,
            "summary": safe_summary,
            "data": safe_data,
            "created_at": now,
        }

    def list_activity(self, limit: int = 100, status: str = "") -> List[Dict[str, Any]]:
        sql = "SELECT * FROM activity"
        params: List[Any] = []
        if status:
            sql += " WHERE status = ?"
            params.append(status)
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            {
                "id": r["id"],
                "action_type": r["action_type"],
                "source": r["source"],
                "status": r["status"],
                "summary": r["summary"],
                "data": json.loads(r["data_json"] or "{}"),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    # --- Benchmarks ---
    def save_benchmark(self, name: str, metrics: Dict[str, Any]) -> Dict[str, Any]:
        bid = str(uuid.uuid4())
        now = _now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO benchmarks (id, name, metrics_json, created_at) VALUES (?, ?, ?, ?)",
                (bid, name, json.dumps(metrics, ensure_ascii=False), now),
            )
            conn.commit()
        return {"id": bid, "name": name, "metrics": metrics, "created_at": now}

    def list_benchmarks(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM benchmarks ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "metrics": json.loads(r["metrics_json"] or "{}"),
                "created_at": r["created_at"],
            }
            for r in rows
        ]


storage_db = StorageDB()
