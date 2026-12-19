"""SENTINEL Local Windows Companion Service (FastAPI on 127.0.0.1:8765).

Authenticated via X-Companion-Token shared with the backend.
Executes real Windows operations: app discovery/launch, ms-settings navigation,
file management, real-time system monitoring, window control, and browser automation.
"""

from __future__ import annotations

import hmac
import os
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from pydantic import BaseModel, Field

from companion.automation.browser_controller import browser_controller
from companion.config import companion_settings
from companion.security import (
    CompanionSecurityError,
    check_companion_permission,
    is_companion_stopped,
    set_companion_stopped,
    verify_companion_approval,
)
from companion.windows.app_discovery import app_discovery
from companion.windows.app_launcher import app_launcher
from companion.windows.file_manager import file_manager
from companion.windows.settings_nav import settings_navigator
from companion.windows.system_monitor import system_monitor
from companion.windows.window_control import window_controller
from companion.services.github_service import push_folder, create_blank_repository, delete_repository
from companion.services.desktop_actions import open_chrome_tab, copy_selected_text, open_whatsapp

app = FastAPI(title="SENTINEL Windows Companion", version="1.0.0")

_STOPPED = False


def verify_token(x_companion_token: str | None = Header(default=None)) -> bool:
    if not x_companion_token or not hmac.compare_digest(x_companion_token, companion_settings.token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid companion authentication token.",
        )
    return True


def _check_not_stopped() -> None:
    if _STOPPED or is_companion_stopped():
        raise HTTPException(status_code=423, detail="Companion is paused by Emergency Stop.")


class LaunchRequest(BaseModel):
    query: str
    args: List[str] = Field(default_factory=list)


class SettingsOpenRequest(BaseModel):
    destination: str


class FileSearchRequest(BaseModel):
    query: str = ""
    extension: Optional[str] = None
    file_type: Optional[str] = None
    modified_days: Optional[int] = None
    folder_only: bool = False
    roots: Optional[List[str]] = None
    limit: int = 30


class FilePathRequest(BaseModel):
    path: str


class FileCopyMoveRequest(BaseModel):
    path: str
    destination: str
    overwrite: bool = False


class FileRenameRequest(BaseModel):
    path: str
    new_name: str


class KillProcessRequest(BaseModel):
    pid: Optional[int] = None
    name: Optional[str] = None


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "os": os.name,
        "stopped": _STOPPED or is_companion_stopped(),
        "browser": browser_controller.status(),
    }


@app.post("/emergency-stop", dependencies=[Depends(verify_token)])
def emergency_stop() -> Dict[str, Any]:
    global _STOPPED
    _STOPPED = True
    set_companion_stopped(True, "Companion emergency stop")
    return {"stopped": True, "message": "Companion paused."}


@app.post("/emergency-reset", dependencies=[Depends(verify_token)])
def emergency_reset() -> Dict[str, Any]:
    global _STOPPED
    _STOPPED = False
    set_companion_stopped(False, "")
    return {"stopped": False, "message": "Companion resumed."}


# --- Apps ---
@app.get("/apps/list", dependencies=[Depends(verify_token)])
def list_apps(query: str = "", refresh: bool = False, limit: int = Query(150, le=500)) -> Dict[str, Any]:
    return app_discovery.list_apps(query=query, refresh=refresh, limit=limit)


@app.post("/apps/launch", dependencies=[Depends(verify_token)])
def launch_app(body: LaunchRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("computer_control")
    return app_launcher.launch(body.query, body.args)


# --- Windows Settings ---
@app.get("/settings/catalog", dependencies=[Depends(verify_token)])
def settings_catalog() -> Dict[str, Any]:
    items = settings_navigator.catalog()
    return {"count": len(items), "items": items}


@app.post("/settings/open", dependencies=[Depends(verify_token)])
def open_settings(body: SettingsOpenRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("computer_control")
    return settings_navigator.open(body.destination)


# --- Files ---
@app.get("/files/locations", dependencies=[Depends(verify_token)])
def file_locations() -> Dict[str, Any]:
    check_companion_permission("file_access")
    return {"locations": file_manager.quick_locations()}


@app.get("/files/list", dependencies=[Depends(verify_token)])
def file_list(path: str, limit: int = 200) -> Dict[str, Any]:
    check_companion_permission("file_access")
    try:
        return file_manager.list_dir(path, limit=limit)
    except CompanionSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.post("/files/search", dependencies=[Depends(verify_token)])
def file_search(body: FileSearchRequest) -> Dict[str, Any]:
    check_companion_permission("file_access")
    try:
        return file_manager.search(
            body.query,
            extension=body.extension,
            file_type=body.file_type,
            modified_days=body.modified_days,
            folder_only=body.folder_only,
            roots=body.roots,
            limit=body.limit,
        )
    except CompanionSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.post("/files/open", dependencies=[Depends(verify_token)])
def file_open(body: FilePathRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("file_access")
    try:
        return file_manager.open_path(body.path)
    except CompanionSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.post("/files/copy", dependencies=[Depends(verify_token)])
def file_copy(body: FileCopyMoveRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("file_access")
    try:
        return file_manager.copy(body.path, body.destination, overwrite=body.overwrite)
    except CompanionSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/files/move", dependencies=[Depends(verify_token)])
def file_move(body: FileCopyMoveRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("file_access")
    try:
        return file_manager.move(body.path, body.destination)
    except CompanionSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/files/rename", dependencies=[Depends(verify_token)])
def file_rename(body: FileRenameRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("file_access")
    try:
        return file_manager.rename(body.path, body.new_name)
    except CompanionSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/files/mkdir", dependencies=[Depends(verify_token)])
def file_mkdir(body: FilePathRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("file_access")
    try:
        return file_manager.mkdir(body.path)
    except CompanionSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/files/delete", dependencies=[Depends(verify_token)])
def file_delete(body: FilePathRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("file_access")
    try:
        return file_manager.delete(body.path)
    except CompanionSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- System Monitor ---
@app.get("/system/summary", dependencies=[Depends(verify_token)])
def sys_summary() -> Dict[str, Any]:
    check_companion_permission("system_monitoring")
    return system_monitor.summary()


@app.get("/system/processes", dependencies=[Depends(verify_token)])
def sys_processes(sort_by: str = "memory", limit: int = Query(25, le=100)) -> Dict[str, Any]:
    check_companion_permission("system_monitoring")
    return system_monitor.processes(sort_by=sort_by, limit=limit)


@app.post("/system/kill", dependencies=[Depends(verify_token)])
def sys_kill(body: KillProcessRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("system_monitoring")
    return system_monitor.kill_process(pid=body.pid, name=body.name)


# --- Window Control ---
@app.post("/window/action", dependencies=[Depends(verify_token)])
def window_action(body: Dict[str, Any]) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("computer_control")
    return window_controller.perform(
        str(body.get("action", "list")),
        hwnd=body.get("hwnd"),
        title=body.get("title"),
    )


# --- Browser ---
@app.post("/browser/action", dependencies=[Depends(verify_token)])
def browser_action(body: Dict[str, Any]) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("browser_automation")
    try:
        return browser_controller.execute(body)
    except CompanionSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


class GitHubPushRequest(BaseModel):
    folder: str
    visibility: str = "private"
    commit_message: str = "Update from SENTINEL"

class ChromeTabRequest(BaseModel):
    url: str = "chrome://newtab/"

class WhatsAppOpenRequest(BaseModel):
    text: str = ""

@app.post("/github/push", dependencies=[Depends(verify_token)])
def github_push(body: GitHubPushRequest, x_companion_approval: str | None = Header(default=None)) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("developer_tools")
    verify_companion_approval("github_push", body.folder, x_companion_approval)
    try:
        return push_folder(body.folder, body.visibility, body.commit_message)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/desktop/chrome/new-tab", dependencies=[Depends(verify_token)])
def chrome_new_tab(body: ChromeTabRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("browser_automation")
    try:
        return open_chrome_tab(body.url)
    except CompanionSecurityError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/desktop/clipboard/copy-selection", dependencies=[Depends(verify_token)])
def copy_selection() -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("computer_control")
    try:
        return copy_selected_text()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/whatsapp/open", dependencies=[Depends(verify_token)])
def whatsapp_open(body: WhatsAppOpenRequest) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("browser_automation")
    return open_whatsapp(body.text)


class GitHubCreateRequest(BaseModel):
    name: str
    visibility: str = "private"

class GitHubDeleteRequest(BaseModel):
    repository: str

@app.post("/github/create", dependencies=[Depends(verify_token)])
def github_create(body: GitHubCreateRequest, x_companion_approval: str | None = Header(default=None)) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("developer_tools")
    verify_companion_approval("github_create_repo", body.name, x_companion_approval)
    try:
        return create_blank_repository(body.name, body.visibility)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/github/delete", dependencies=[Depends(verify_token)])
def github_delete(body: GitHubDeleteRequest, x_companion_approval: str | None = Header(default=None)) -> Dict[str, Any]:
    _check_not_stopped()
    check_companion_permission("developer_tools")
    verify_companion_approval("github_delete_repo", body.repository, x_companion_approval)
    try:
        return delete_repository(body.repository)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
