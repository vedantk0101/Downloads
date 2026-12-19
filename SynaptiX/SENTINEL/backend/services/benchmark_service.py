"""Real measured benchmark suite for SENTINEL Benchmark Lab."""

from __future__ import annotations

import time
from typing import Any, Dict, List

from backend.ai.groq_client import GroqAPIError, groq_client
from backend.config import settings
from backend.services.companion_client import CompanionUnavailableError, companion_client
from backend.services.storage_db import storage_db


class BenchmarkService:
    async def run_suite(self, include_groq: bool = False) -> Dict[str, Any]:
        checks: List[Dict[str, Any]] = []

        # 1. SQLite storage roundtrip
        t0 = time.perf_counter()
        _ = storage_db.list_memories()
        checks.append({
            "name": "Persistent Storage Query",
            "status": "passed",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "detail": "SQLite memories query succeeded.",
        })

        # 2. Companion health check
        t0 = time.perf_counter()
        health = await companion_client.health()
        ok = health.get("status") == "ok"
        checks.append({
            "name": "Windows Companion Health",
            "status": "passed" if ok else "unavailable",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "detail": "Companion online." if ok else health.get("error", "Offline"),
        })

        # 3. Real-time system monitor check
        if ok:
            t0 = time.perf_counter()
            try:
                sys_data = await companion_client.get("/system/summary", timeout=10.0)
                checks.append({
                    "name": "Real-Time System Monitor",
                    "status": "passed",
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "detail": f"CPU {sys_data.get('cpu', {}).get('usage_percent', 'n/a')}% | RAM {sys_data.get('memory', {}).get('usage_percent', 'n/a')}%",
                })
            except CompanionUnavailableError as exc:
                checks.append({
                    "name": "Real-Time System Monitor",
                    "status": "failed",
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "detail": str(exc),
                })

            t0 = time.perf_counter()
            try:
                apps = await companion_client.get("/apps/list", timeout=10.0)
                checks.append({
                    "name": "Windows App Discovery Index",
                    "status": "passed",
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "detail": f"{len(apps.get('apps', []))} installed applications indexed.",
                })
            except CompanionUnavailableError as exc:
                checks.append({
                    "name": "Windows App Discovery Index",
                    "status": "failed",
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                    "detail": str(exc),
                })

        # 4. Optional Groq live API latency test
        if include_groq:
            if not settings.groq_configured:
                checks.append({
                    "name": "Groq Cloud API Latency",
                    "status": "skipped",
                    "latency_ms": 0.0,
                    "detail": "GROQ_API_KEY is not configured.",
                })
            else:
                try:
                    res = await groq_client.test_connection()
                    checks.append({
                        "name": "Groq Cloud API Latency",
                        "status": "passed",
                        "latency_ms": res["latency_ms"],
                        "detail": f"Model: {res['model']} | Reply: {res['reply'][:40]}",
                    })
                except GroqAPIError as exc:
                    checks.append({
                        "name": "Groq Cloud API Latency",
                        "status": "failed",
                        "latency_ms": 0.0,
                        "detail": str(exc),
                    })

        passed = sum(1 for c in checks if c["status"] == "passed")
        metrics = {
            "total_checks": len(checks),
            "passed": passed,
            "checks": checks,
            "avg_latency_ms": round(
                sum(c["latency_ms"] for c in checks if c["status"] == "passed") / max(passed, 1), 2
            ),
        }
        return storage_db.save_benchmark("SENTINEL System & Pipeline Benchmark", metrics)


benchmark_service = BenchmarkService()
