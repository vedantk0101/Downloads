"""Shared API request/response Pydantic schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StandardResponse(BaseModel):
    success: bool
    action_type: str = "general"
    result: str = ""
    data: Any = None
    error: Optional[str] = None
    status: str = "completed"  # completed | failed | confirmation_required | clarification_needed | cancelled | unsupported
    confirmation_id: Optional[str] = None
    timestamp: str = Field(default_factory=utc_now_iso)


class CommandRequest(BaseModel):
    instruction: str = Field(..., min_length=1, max_length=8000)
    conversation_id: Optional[str] = None
    source: str = Field(default="typed")  # typed | voice | workspace | control | browser | files
    auto_execute: bool = True
    context: Dict[str, Any] = Field(default_factory=dict)


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=16000)
    conversation_id: Optional[str] = None
    stream: bool = False
    execute_actions: bool = True
    attached_file_paths: List[str] = Field(default_factory=list)


class ConversationCreateRequest(BaseModel):
    title: str = Field(default="New conversation", max_length=200)


class MemoryCreateRequest(BaseModel):
    key: str = Field(..., min_length=1, max_length=120)
    value: str = Field(..., min_length=1, max_length=4000)
    category: str = Field(default="general", max_length=60)
    tags: List[str] = Field(default_factory=list)


class MemoryUpdateRequest(BaseModel):
    value: Optional[str] = Field(default=None, max_length=4000)
    category: Optional[str] = Field(default=None, max_length=60)
    tags: Optional[List[str]] = None


class PermissionUpdateRequest(BaseModel):
    granted: bool
    scope: str = Field(default="standard", max_length=120)
    ask_for_sensitive: bool = True


class ConfirmationDecisionRequest(BaseModel):
    confirmation_id: str
    approved: bool


class GroqConfigUpdateRequest(BaseModel):
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None
    persist_env: bool = False


class FileOpRequest(BaseModel):
    path: str
    destination: Optional[str] = None
    new_name: Optional[str] = None
    overwrite: bool = False


class BrowserNavigateRequest(BaseModel):
    action: str  # open_url | search | back | forward | refresh | new_tab | close_tab | list_tabs | read_page | find_in_page | click | type
    url: Optional[str] = None
    query: Optional[str] = None
    selector: Optional[str] = None
    text: Optional[str] = None
    tab_index: Optional[int] = None
    use_playwright: bool = True
    confirmed: bool = False


class WindowActionRequest(BaseModel):
    action: str  # list | focus | minimize | maximize | restore | close | screenshot
    hwnd: Optional[int] = None
    title: Optional[str] = None


class DeveloperRunRequest(BaseModel):
    project_path: str
    command_key: str  # allowlisted key such as python_version, node_version, pytest, npm_build, npm_test, pip_list, etc.
    args: List[str] = Field(default_factory=list)
    confirmed: bool = False


class VoiceCommandRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    utterance_id: Optional[str] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
