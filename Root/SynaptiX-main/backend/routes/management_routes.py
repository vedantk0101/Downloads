"""Developer Tools, Memory Center, Permissions, Activity/Audit, and Benchmark Lab routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.ai.intent_engine import intent_engine
from backend.schemas.actions import ActionType, PermissionCategory, ProposedAction
from backend.schemas.api import (
    ConfirmationDecisionRequest,
    DeveloperRunRequest,
    MemoryCreateRequest,
    MemoryUpdateRequest,
    PermissionUpdateRequest,
    StandardResponse,
)
from backend.security.audit import audit_logger, emergency_stop
from backend.security.auth import verify_api_auth
from backend.security.permissions import permission_manager
from backend.security.validator import SecurityValidationError, validate_dev_command
from backend.services.benchmark_service import benchmark_service
from backend.services.companion_client import companion_client
from backend.services.developer_service import developer_service
from backend.services.storage_db import storage_db

router = APIRouter()


# --- Developer Tools ---
@router.get("/api/developer/tools", dependencies=[Depends(verify_api_auth)])
async def dev_tools() -> StandardResponse:
    data = developer_service.discover_tools()
    return StandardResponse(success=True, action_type="developer_tools", result="Developer toolchain discovered.", data=data)


@router.post("/api/developer/inspect", dependencies=[Depends(verify_api_auth)])
async def dev_inspect(body: Dict[str, Any]) -> StandardResponse:
    try:
        data = developer_service.inspect_project(str(body.get("project_path", "")))
        return StandardResponse(success=True, action_type="inspect_project", result=f"Inspected {data['name']}.", data=data)
    except Exception as exc:
        return StandardResponse(success=False, action_type="inspect_project", result=str(exc), error=str(exc), status="failed")


@router.post("/api/developer/run", dependencies=[Depends(verify_api_auth)])
async def dev_run(body: DeveloperRunRequest) -> StandardResponse:
    perm = permission_manager.get_permission(PermissionCategory.DEVELOPER_TOOLS)
    if not perm["granted"]:
        return StandardResponse(success=False, action_type="developer_run", result="Permission 'Developer Tools' is disabled.", status="failed")
    try:
        _, requires_confirm, label = validate_dev_command(body.command_key, body.args)
    except SecurityValidationError as exc:
        return StandardResponse(success=False, action_type="developer_run", result=str(exc), error=str(exc), status="failed")

    if requires_confirm:
        record = permission_manager.create_confirmation(
            action_type="developer_run",
            summary=f"Run '{label}' in {body.project_path}",
            parameters=body.model_dump(exclude={"confirmed"}),
            category=PermissionCategory.DEVELOPER_TOOLS.value,
        )
        return StandardResponse(
            success=True,
            action_type="developer_run",
            result=f"Confirmation required to run '{label}'.",
            data=record,
            status="confirmation_required",
            confirmation_id=record["confirmation_id"],
        )

    try:
        data = developer_service.run_allowlisted_command(body.project_path, body.command_key, body.args)
        storage_db.log_activity(
            action_type="developer_run",
            source="developer_tools",
            status="completed" if data["success"] else "failed",
            summary=f"{label} exited {data['exit_code']}",
            data={"cwd": data["cwd"]},
        )
        return StandardResponse(
            success=data["success"],
            action_type="developer_run",
            result=f"{label} exited with code {data['exit_code']}.",
            data=data,
            status="completed" if data["success"] else "failed",
        )
    except Exception as exc:
        return StandardResponse(success=False, action_type="developer_run", result=str(exc), error=str(exc), status="failed")


# --- Memory Center ---
@router.get("/api/memory", dependencies=[Depends(verify_api_auth)])
async def list_memories(query: str = "", category: str = "") -> StandardResponse:
    items = storage_db.list_memories(query=query, category=category)
    return StandardResponse(success=True, action_type="memory_list", result=f"{len(items)} memory item(s).", data={"memories": items})


@router.post("/api/memory", dependencies=[Depends(verify_api_auth)])
async def save_memory(body: MemoryCreateRequest) -> StandardResponse:
    item = storage_db.save_memory(body.key, body.value, body.category, body.tags)
    return StandardResponse(success=True, action_type="memory_save", result=f"Saved memory '{item['key']}'.", data=item)


@router.put("/api/memory/{memory_id}", dependencies=[Depends(verify_api_auth)])
async def update_memory(memory_id: str, body: MemoryUpdateRequest) -> StandardResponse:
    item = storage_db.update_memory(memory_id, value=body.value, category=body.category, tags=body.tags)
    if not item:
        raise HTTPException(status_code=404, detail="Memory item not found.")
    return StandardResponse(success=True, action_type="memory_update", result=f"Updated memory '{item['key']}'.", data=item)


@router.delete("/api/memory/{memory_id}", dependencies=[Depends(verify_api_auth)])
async def delete_memory(memory_id: str) -> StandardResponse:
    ok = storage_db.delete_memory(memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Memory item not found.")
    return StandardResponse(success=True, action_type="memory_delete", result="Memory deleted.")


# --- Permissions, Confirmations & Emergency Stop ---
@router.get("/api/permissions", dependencies=[Depends(verify_api_auth)])
async def get_permissions() -> StandardResponse:
    return StandardResponse(
        success=True,
        action_type="permissions_list",
        result="Permissions retrieved.",
        data={
            "permissions": permission_manager.list_permissions(),
            "pending_confirmations": permission_manager.list_pending(),
            "emergency_stop": emergency_stop.status(),
        },
    )


@router.put("/api/permissions/{category}", dependencies=[Depends(verify_api_auth)])
async def update_permission(category: str, body: PermissionUpdateRequest) -> StandardResponse:
    try:
        cat = PermissionCategory(category)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown permission category: {category}") from exc
    updated = permission_manager.update_permission(
        cat, granted=body.granted, scope=body.scope, ask_for_sensitive=body.ask_for_sensitive
    )
    audit_logger.record(
        event_type="permission_change",
        category=cat.value,
        status="granted" if body.granted else "revoked",
        summary=f"Permission '{updated['label']}' {'enabled' if body.granted else 'revoked'}.",
        source="settings",
    )
    return StandardResponse(success=True, action_type="permission_update", result=f"{updated['label']} updated.", data=updated)


@router.post("/api/permissions/confirm", dependencies=[Depends(verify_api_auth)])
async def resolve_confirmation(body: ConfirmationDecisionRequest) -> StandardResponse:
    record = permission_manager.pop_confirmation(body.confirmation_id)
    if not record:
        return StandardResponse(success=False, action_type="confirmation", result="Confirmation expired or not found.", status="failed")
    if not body.approved:
        audit_logger.record(
            event_type=record["action_type"],
            category=record["category"],
            status="rejected",
            summary=f"User declined: {record['summary']}",
            source="user",
        )
        return StandardResponse(success=True, action_type="confirmation", result="Action cancelled by user.", status="cancelled")

    if emergency_stop.is_stopped:
        return StandardResponse(
            success=False,
            action_type="emergency_stop",
            result="Cannot execute confirmed action while Emergency Stop is active.",
            status="cancelled",
        )

    audit_logger.record(
        event_type=record["action_type"],
        category=record["category"],
        status="approved",
        summary=f"User approved: {record['summary']}",
        source="user",
    )

    # Execute approved sensitive action
    if record["action_type"] == "developer_run":
        params = record["parameters"]
        data = developer_service.run_allowlisted_command(
            params["project_path"], params["command_key"], params.get("args", [])
        )
        return StandardResponse(
            success=data["success"],
            action_type="developer_run",
            result=f"{data['label']} exited with code {data['exit_code']}.",
            data=data,
            status="completed" if data["success"] else "failed",
        )

    act = ProposedAction(
        action_type=ActionType(record["action_type"]),
        parameters=record["parameters"],
        description=record["summary"],
    )
    return await intent_engine.execute_action(act, source="confirmed", confirmed=True)


@router.post("/api/permissions/emergency-stop", dependencies=[Depends(verify_api_auth)])
async def trigger_emergency_stop() -> StandardResponse:
    state = emergency_stop.trigger("User pressed Emergency Stop")
    companion_notified = False
    companion_error = ""
    try:
        await companion_client.post("/emergency-stop", {})
        companion_notified = True
    except Exception as exc:
        companion_error = str(exc)
    state["companion_notified"] = companion_notified
    if companion_error:
        state["companion_error"] = companion_error
    audit_logger.record(
        event_type="emergency_stop",
        category="security",
        status="triggered",
        summary="Emergency Stop activated.",
        details=state,
        source="user",
    )
    return StandardResponse(success=True, action_type="emergency_stop", result="Emergency Stop activated. Active automation paused.", data=state)


@router.post("/api/permissions/emergency-reset", dependencies=[Depends(verify_api_auth)])
async def reset_emergency_stop() -> StandardResponse:
    state = emergency_stop.reset()
    companion_notified = False
    companion_error = ""
    try:
        await companion_client.post("/emergency-reset", {})
        companion_notified = True
    except Exception as exc:
        companion_error = str(exc)
    state["companion_notified"] = companion_notified
    if companion_error:
        state["companion_error"] = companion_error
    audit_logger.record(
        event_type="emergency_stop",
        category="security",
        status="reset",
        summary="Emergency Stop cleared.",
        details=state,
        source="user",
    )
    return StandardResponse(success=True, action_type="emergency_reset", result="Emergency Stop cleared. Ready.", data=state)


# --- Live Activity & Audit ---
@router.get("/api/activity", dependencies=[Depends(verify_api_auth)])
async def list_activity(limit: int = Query(100, le=300), status: str = "") -> StandardResponse:
    return StandardResponse(
        success=True,
        action_type="activity_list",
        result="Activity log retrieved.",
        data={
            "activities": storage_db.list_activity(limit=limit, status=status),
            "audit": audit_logger.recent(limit=limit),
        },
    )


# --- Benchmark Lab ---
@router.get("/api/benchmarks", dependencies=[Depends(verify_api_auth)])
async def list_benchmarks() -> StandardResponse:
    return StandardResponse(
        success=True,
        action_type="benchmarks_list",
        result="Benchmarks retrieved.",
        data={"benchmarks": storage_db.list_benchmarks()},
    )


@router.post("/api/benchmarks/run", dependencies=[Depends(verify_api_auth)])
async def run_benchmark(body: Dict[str, Any] = {}) -> StandardResponse:
    include_groq = bool(body.get("include_groq", False))
    res = await benchmark_service.run_suite(include_groq=include_groq)
    return StandardResponse(
        success=True,
        action_type="benchmark_run",
        result=f"Benchmark finished: {res['metrics']['passed']}/{res['metrics']['total_checks']} passed.",
        data=res,
    )
