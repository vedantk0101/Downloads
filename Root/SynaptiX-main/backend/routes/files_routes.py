"""Files, Folders, and Document Intelligence API routes."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

from backend.ai.intent_engine import intent_engine
from backend.config import settings
from backend.schemas.actions import ActionType, ProposedAction
from backend.schemas.api import FileOpRequest, StandardResponse
from backend.security.auth import verify_api_auth
from backend.security.validator import SecurityValidationError, validate_file_path
from backend.services.companion_client import CompanionUnavailableError, companion_client
from backend.services.document_service import document_service

router = APIRouter()


@router.get("/api/files/locations", dependencies=[Depends(verify_api_auth)])
async def file_locations() -> StandardResponse:
    try:
        data = await companion_client.get("/files/locations")
        return StandardResponse(success=True, action_type="file_locations", result="Quick locations retrieved.", data=data)
    except CompanionUnavailableError as exc:
        return StandardResponse(success=False, action_type="file_locations", result=str(exc), error=str(exc), status="failed")


@router.get("/api/files/list", dependencies=[Depends(verify_api_auth)])
async def file_list(path: str) -> StandardResponse:
    try:
        validated = validate_file_path(path, allow_nonexistent=False, write_operation=False)
        data = await companion_client.get("/files/list", {"path": str(validated)})
        return StandardResponse(success=bool(data.get("success", True)), action_type="file_list", result=f"Listed {validated.name}.", data=data)
    except (SecurityValidationError, CompanionUnavailableError) as exc:
        return StandardResponse(success=False, action_type="file_list", result=str(exc), error=str(exc), status="failed")


@router.post("/api/files/search", dependencies=[Depends(verify_api_auth)])
async def file_search(body: Dict[str, Any]) -> StandardResponse:
    act = ProposedAction(action_type=ActionType.SEARCH_FILES, parameters=body, description=f"Search files: {body.get('query', '')}")
    return await intent_engine.execute_action(act, source="files")


@router.post("/api/files/open", dependencies=[Depends(verify_api_auth)])
async def file_open(body: FileOpRequest) -> StandardResponse:
    act = ProposedAction(action_type=ActionType.OPEN_FILE, parameters={"path": body.path}, description=f"Open {body.path}")
    return await intent_engine.execute_action(act, source="files")


@router.post("/api/files/copy", dependencies=[Depends(verify_api_auth)])
async def file_copy(body: FileOpRequest) -> StandardResponse:
    act = ProposedAction(
        action_type=ActionType.FILE_COPY,
        parameters={"path": body.path, "destination": body.destination, "overwrite": body.overwrite},
        description=f"Copy {body.path} to {body.destination}",
    )
    return await intent_engine.execute_action(act, source="files")


@router.post("/api/files/move", dependencies=[Depends(verify_api_auth)])
async def file_move(body: FileOpRequest) -> StandardResponse:
    act = ProposedAction(
        action_type=ActionType.FILE_MOVE,
        parameters={"path": body.path, "destination": body.destination},
        description=f"Move {body.path} to {body.destination}",
    )
    return await intent_engine.execute_action(act, source="files")


@router.post("/api/files/rename", dependencies=[Depends(verify_api_auth)])
async def file_rename(body: FileOpRequest) -> StandardResponse:
    act = ProposedAction(
        action_type=ActionType.FILE_RENAME,
        parameters={"path": body.path, "new_name": body.new_name},
        description=f"Rename {body.path} to {body.new_name}",
    )
    return await intent_engine.execute_action(act, source="files")


@router.post("/api/files/mkdir", dependencies=[Depends(verify_api_auth)])
async def file_mkdir(body: FileOpRequest) -> StandardResponse:
    act = ProposedAction(
        action_type=ActionType.FILE_CREATE_FOLDER,
        parameters={"path": body.path},
        description=f"Create folder {body.path}",
    )
    return await intent_engine.execute_action(act, source="files")


@router.post("/api/files/delete", dependencies=[Depends(verify_api_auth)])
async def file_delete(body: Dict[str, Any]) -> StandardResponse:
    path = str(body.get("path", ""))
    act = ProposedAction(
        action_type=ActionType.FILE_DELETE,
        parameters={"path": path},
        description=f"Delete {path}",
        requires_confirmation=True,
    )
    # Never accept raw confirmed=True from request body; require /api/permissions/confirm
    return await intent_engine.execute_action(act, source="files", confirmed=False)


# --- Document Intelligence ---
@router.post("/api/documents/read", dependencies=[Depends(verify_api_auth)])
async def doc_read(body: Dict[str, Any]) -> StandardResponse:
    try:
        data = document_service.read_document(str(body.get("path", "")))
        return StandardResponse(
            success=True,
            action_type="read_document",
            result=f"Read {data['metadata']['name']} ({data['char_count']} characters).",
            data=data,
        )
    except Exception as exc:
        return StandardResponse(success=False, action_type="read_document", result=str(exc), error=str(exc), status="failed")


@router.post("/api/documents/search", dependencies=[Depends(verify_api_auth)])
async def doc_search(body: Dict[str, Any]) -> StandardResponse:
    try:
        data = document_service.search_in_document(str(body.get("path", "")), str(body.get("query", "")))
        return StandardResponse(
            success=True,
            action_type="search_document",
            result=f"Found {data['match_count']} match(es).",
            data=data,
        )
    except Exception as exc:
        return StandardResponse(success=False, action_type="search_document", result=str(exc), error=str(exc), status="failed")


@router.post("/api/documents/compare", dependencies=[Depends(verify_api_auth)])
async def doc_compare(body: Dict[str, Any]) -> StandardResponse:
    try:
        data = document_service.compare_documents(str(body.get("path_a", "")), str(body.get("path_b", "")))
        return StandardResponse(
            success=True,
            action_type="compare_documents",
            result=f"Similarity: {data['similarity_percent']}%.",
            data=data,
        )
    except Exception as exc:
        return StandardResponse(success=False, action_type="compare_documents", result=str(exc), error=str(exc), status="failed")


@router.post("/api/documents/convert", dependencies=[Depends(verify_api_auth)])
async def doc_convert(body: Dict[str, Any]) -> StandardResponse:
    try:
        data = document_service.convert_document(str(body.get("path", "")), str(body.get("target_format", "pdf")))
        return StandardResponse(
            success=True,
            action_type="convert_document",
            result=f"Converted to {data['output_path']} ({data['engine']}).",
            data=data,
        )
    except Exception as exc:
        return StandardResponse(success=False, action_type="convert_document", result=str(exc), error=str(exc), status="failed")


@router.post("/api/documents/upload", dependencies=[Depends(verify_api_auth)])
async def doc_upload(request: Request) -> StandardResponse:
    content_type = request.headers.get("content-type", "")
    uploads_dir = settings.storage_dir / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)

    if "application/json" in content_type.lower():
        payload = await request.json()
        safe_name = Path(str(payload.get("filename") or "upload.txt")).name
        b64 = str(payload.get("content_base64") or "")
        if not b64:
            return StandardResponse(success=False, action_type="upload_document", result="File content is required.", status="failed")
        try:
            content = base64.b64decode(b64)
        except Exception as exc:
            return StandardResponse(success=False, action_type="upload_document", result=f"Invalid base64 upload: {exc}", status="failed")
    else:
        try:
            form = await request.form()
            file_obj = form.get("file")
            if file_obj is None:
                return StandardResponse(success=False, action_type="upload_document", result="Missing 'file' field.", status="failed")
            safe_name = Path(getattr(file_obj, "filename", "upload.txt") or "upload.txt").name
            content = await file_obj.read()
        except Exception as exc:
            return StandardResponse(
                success=False,
                action_type="upload_document",
                result=f"Multipart upload unavailable ({exc}). Use JSON base64 upload or install python-multipart.",
                status="failed",
            )

    if len(content) > 25 * 1024 * 1024:
        return StandardResponse(success=False, action_type="upload_document", result="File exceeds 25 MB upload limit.", status="failed")

    target = uploads_dir / safe_name
    counter = 1
    while target.exists():
        target = uploads_dir / f"{Path(safe_name).stem}_{counter}{Path(safe_name).suffix}"
        counter += 1
    target.write_bytes(content)
    return StandardResponse(
        success=True,
        action_type="upload_document",
        result=f"Uploaded {target.name}.",
        data={"path": str(target), "name": target.name, "size_bytes": len(content)},
    )
