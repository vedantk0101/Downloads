"""Health, configuration, and real-time system monitoring routes."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.ai.groq_client import GroqAPIError, groq_client
from backend.config import ENV_FILE, settings
from backend.schemas.actions import ActionType, ProposedAction
from backend.schemas.api import GroqConfigUpdateRequest, StandardResponse
from backend.security.auth import verify_api_auth
from backend.security.audit import emergency_stop
from backend.security.permissions import PermissionCategory, permission_manager
from backend.services.companion_client import CompanionUnavailableError, companion_client
from backend.ai.intent_engine import intent_engine

router = APIRouter()


@router.get("/api/health")
async def health_check() -> Dict[str, Any]:
    comp = await companion_client.health()
    return {
        "status": "ok",
        "service": "SENTINEL Backend",
        "groq": settings.masked_groq_status(),
        "companion": comp,
        "emergency_stop": emergency_stop.status(),
    }


@router.get("/api/config/groq", dependencies=[Depends(verify_api_auth)])
async def get_groq_config() -> StandardResponse:
    return StandardResponse(
        success=True,
        action_type="groq_config",
        result="Groq configuration status retrieved.",
        data=settings.masked_groq_status(),
    )


@router.post("/api/config/groq", dependencies=[Depends(verify_api_auth)])
async def update_groq_config(body: GroqConfigUpdateRequest) -> StandardResponse:
    settings.update_groq_runtime(api_key=body.api_key, base_url=body.base_url, model=body.model)
    if body.persist_env:
        _upsert_env(
            ENV_FILE,
            {
                "GROQ_API_KEY": settings.groq_api_key,
                "GROQ_BASE_URL": settings.groq_base_url,
                "GROQ_MODEL": settings.groq_model,
            },
        )
    return StandardResponse(
        success=True,
        action_type="groq_config",
        result="Groq configuration updated.",
        data=settings.masked_groq_status(),
    )


@router.post("/api/config/groq/test", dependencies=[Depends(verify_api_auth)])
async def test_groq_connection() -> StandardResponse:
    try:
        res = await groq_client.test_connection()
        return StandardResponse(
            success=True,
            action_type="groq_test",
            result=f"Connected to {res['model']} ({res['latency_ms']} ms).",
            data=res,
        )
    except GroqAPIError as exc:
        return StandardResponse(
            success=False,
            action_type="groq_test",
            result=str(exc),
            error=str(exc),
            status="failed",
        )


def _upsert_env(env_path: Path, updates: Dict[str, str]) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    remaining = dict(updates)
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if "=" in stripped and not stripped.startswith("#"):
            k = stripped.split("=", 1)[0].strip()
            if k in remaining:
                new_lines.append(f"{k}={remaining.pop(k)}")
                continue
        new_lines.append(line)
    for k, v in remaining.items():
        new_lines.append(f"{k}={v}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


@router.get("/api/system/summary", dependencies=[Depends(verify_api_auth)])
async def system_summary() -> StandardResponse:
    perm = permission_manager.get_permission(PermissionCategory.SYSTEM_MONITORING)
    if not perm["granted"]:
        return StandardResponse(
            success=False,
            action_type="monitor_system",
            result="Permission 'System Monitoring' is disabled.",
            status="failed",
        )
    try:
        data = await companion_client.get("/system/summary")
        return StandardResponse(success=True, action_type="monitor_system", result="System metrics retrieved.", data=data)
    except CompanionUnavailableError as exc:
        return StandardResponse(success=False, action_type="monitor_system", result=str(exc), error=str(exc), status="failed")


@router.get("/api/system/processes", dependencies=[Depends(verify_api_auth)])
async def system_processes(sort_by: str = "memory", limit: int = Query(25, le=100)) -> StandardResponse:
    perm = permission_manager.get_permission(PermissionCategory.SYSTEM_MONITORING)
    if not perm["granted"]:
        return StandardResponse(success=False, action_type="list_processes", result="Permission 'System Monitoring' is disabled.", status="failed")
    try:
        data = await companion_client.get("/system/processes", {"sort_by": sort_by, "limit": limit})
        return StandardResponse(success=True, action_type="list_processes", result="Processes retrieved.", data=data)
    except CompanionUnavailableError as exc:
        return StandardResponse(success=False, action_type="list_processes", result=str(exc), error=str(exc), status="failed")


@router.post("/api/system/kill", dependencies=[Depends(verify_api_auth)])
async def kill_process(body: Dict[str, Any]) -> StandardResponse:
    pid = body.get("pid")
    name = body.get("name")
    action = ProposedAction(
        action_type=ActionType.KILL_PROCESS,
        parameters={"pid": pid, "name": name},
        description=f"Terminate process {name or ''} (PID {pid})",
        requires_confirmation=True,
    )
    # Never accept raw confirmed=True from request body; require /api/permissions/confirm
    return await intent_engine.execute_action(action, source="task_manager", confirmed=False)
