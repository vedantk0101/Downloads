"""Structured action types and Pydantic validation models for SENTINEL."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class PermissionCategory(str, Enum):
    COMPUTER_CONTROL = "computer_control"
    FILE_ACCESS = "file_access"
    BROWSER_AUTOMATION = "browser_automation"
    DEVELOPER_TOOLS = "developer_tools"
    SYSTEM_MONITORING = "system_monitoring"


class ActionType(str, Enum):
    RESPOND_ONLY = "respond_only"
    CLARIFY = "clarify"
    LAUNCH_APPLICATION = "launch_application"
    OPEN_FILE = "open_file"
    OPEN_FOLDER = "open_folder"
    OPEN_IN_EDITOR = "open_in_editor"
    OPEN_WEBSITE = "open_website"
    SEARCH_WEB = "search_web"
    NAVIGATE_SETTINGS = "navigate_settings"
    SEARCH_FILES = "search_files"
    FILE_COPY = "file_copy"
    FILE_MOVE = "file_move"
    FILE_RENAME = "file_rename"
    FILE_CREATE_FOLDER = "file_create_folder"
    FILE_DELETE = "file_delete"
    READ_DOCUMENT = "read_document"
    CONVERT_DOCUMENT = "convert_document"
    MONITOR_SYSTEM = "monitor_system"
    LIST_PROCESSES = "list_processes"
    KILL_PROCESS = "kill_process"
    BROWSER_ACTION = "browser_action"
    GITHUB_PUSH = "github_push"
    GITHUB_CREATE_REPO = "github_create_repo"
    GITHUB_DELETE_REPO = "github_delete_repo"
    COPY_SELECTED_TEXT = "copy_selected_text"
    OPEN_CHROME_TAB = "open_chrome_tab"
    OPEN_WHATSAPP = "open_whatsapp"
    WINDOW_CONTROL = "window_control"
    TAKE_SCREENSHOT = "take_screenshot"
    DEVELOPER_ACTION = "developer_action"
    MEMORY_SAVE = "memory_save"
    MEMORY_SEARCH = "memory_search"
    MEMORY_DELETE = "memory_delete"
    STOP_LISTENING = "stop_listening"


class ProposedAction(BaseModel):
    action_type: ActionType
    parameters: Dict[str, Any] = Field(default_factory=dict)
    description: str = ""
    requires_confirmation: bool = False
    reason: str = ""


class IntentPlan(BaseModel):
    understood_intent: str = ""
    assistant_reply: str = ""
    needs_clarification: bool = False
    clarification_question: Optional[str] = None
    actions: List[ProposedAction] = Field(default_factory=list)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    follow_up_context: Dict[str, Any] = Field(default_factory=dict)
