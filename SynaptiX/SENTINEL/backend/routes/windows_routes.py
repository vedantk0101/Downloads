"""Windows Applications, Settings Navigation, Window Control, and Browser Automation routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query

from backend.ai.intent_engine import intent_engine
from backend.schemas.actions import ActionType, ProposedAction
from backend.schemas.api import BrowserNavigateRequest, StandardResponse, WindowActionRequest
from backend.security.auth import verify_api_auth
from backend.security.permissions import PermissionCategory, permission_manager
from backend.security.validator import SecurityValidationError, validate_url
from backend.services.companion_client import CompanionUnavailableError, companion_client

router = APIRouter()


# --- Applications ---
@router.get("/api/apps", dependencies=[Depends(verify_api_auth)])
async def list_apps(query: str = "", refresh: bool = False, limit: int = Query(150, le=500)) -> StandardResponse:
    try:
        data = await companion_client.get("/apps/list", {"query": query, "refresh": refresh, "limit": limit})
        return StandardResponse(success=True, action_type="apps_list", result=f"{data.get('count', 0)} application(s) indexed.", data=data)
    except CompanionUnavailableError as exc:
        return StandardResponse(success=False, action_type="apps_list", result=str(exc), error=str(exc), status="failed")


@router.post("/api/apps/launch", dependencies=[Depends(verify_api_auth)])
async def launch_app(body: Dict[str, Any]) -> StandardResponse:
    action = ProposedAction(
        action_type=ActionType.LAUNCH_APPLICATION,
        parameters={"app_name": body.get("query") or body.get("app_name", ""), "args": body.get("args", [])},
        description=f"Launch application {body.get('query') or body.get('app_name', '')}",
    )
    return await intent_engine.execute_action(action, source="computer_control")


# --- Windows Settings Navigation ---
@router.get("/api/windows-settings/catalog", dependencies=[Depends(verify_api_auth)])
async def settings_catalog() -> StandardResponse:
    try:
        data = await companion_client.get("/settings/catalog")
        return StandardResponse(success=True, action_type="settings_catalog", result="Windows Settings catalog loaded.", data=data)
    except CompanionUnavailableError as exc:
        return StandardResponse(success=False, action_type="settings_catalog", result=str(exc), error=str(exc), status="failed")


@router.post("/api/windows-settings/open", dependencies=[Depends(verify_api_auth)])
async def open_settings(body: Dict[str, Any]) -> StandardResponse:
    action = ProposedAction(
        action_type=ActionType.NAVIGATE_SETTINGS,
        parameters={"destination": body.get("destination", "")},
        description=f"Open Windows Settings: {body.get('destination', '')}",
    )
    return await intent_engine.execute_action(action, source="computer_control")


# --- Window Control ---
@router.post("/api/windows/control", dependencies=[Depends(verify_api_auth)])
async def window_control(body: WindowActionRequest) -> StandardResponse:
    if body.action == "screenshot":
        action = ProposedAction(action_type=ActionType.TAKE_SCREENSHOT, parameters={}, description="Take screenshot")
    else:
        action = ProposedAction(
            action_type=ActionType.WINDOW_CONTROL,
            parameters=body.model_dump(exclude_none=True),
            description=f"Window action: {body.action}",
        )
    return await intent_engine.execute_action(action, source="computer_control")


# --- Browser Automation ---
@router.get("/api/browser/status", dependencies=[Depends(verify_api_auth)])
async def browser_status() -> StandardResponse:
    try:
        data = await companion_client.post("/browser/action", {"action": "status"})
        return StandardResponse(success=True, action_type="browser_status", result="Browser status retrieved.", data=data)
    except CompanionUnavailableError as exc:
        return StandardResponse(success=False, action_type="browser_status", result=str(exc), error=str(exc), status="failed")


@router.post("/api/browser/action", dependencies=[Depends(verify_api_auth)])
async def browser_action(body: BrowserNavigateRequest) -> StandardResponse:
    perm = permission_manager.get_permission(PermissionCategory.BROWSER_AUTOMATION)
    if not perm["granted"]:
        return StandardResponse(success=False, action_type="browser_action", result="Permission 'Browser Automation' is disabled.", status="failed")

    params = body.model_dump(exclude_none=True)
    if body.action == "open_url" and body.url:
        try:
            params["url"] = validate_url(body.url)
        except SecurityValidationError as exc:
            return StandardResponse(success=False, action_type="open_website", result=str(exc), error=str(exc), status="failed")
        act = ProposedAction(action_type=ActionType.OPEN_WEBSITE, parameters=params, description=f"Open {params['url']}")
    elif body.action == "search" and body.query:
        act = ProposedAction(action_type=ActionType.SEARCH_WEB, parameters=params, description=f"Search Google for {body.query}")
    else:
        act = ProposedAction(
            action_type=ActionType.BROWSER_ACTION,
            parameters=params,
            description=f"Browser action: {body.action}",
            requires_confirmation=body.action in {"click", "type"} and not body.confirmed,
        )
    return await intent_engine.execute_action(act, source="browser", confirmed=body.confirmed)
