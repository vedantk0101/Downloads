"""AI Workspace, centralized natural-language command engine, and voice input routes.

Voice input ONLY — strictly zero text-to-speech / spoken output.
"""

from __future__ import annotations

import json
import threading
import time
from collections import OrderedDict
from typing import Any, AsyncIterator, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.ai.intent_engine import intent_engine
from backend.ai.prompts import CHAT_SYSTEM_PROMPT
from backend.ai.groq_client import GroqAPIError, groq_client
from backend.schemas.api import (
    ChatMessageRequest,
    CommandRequest,
    ConversationCreateRequest,
    StandardResponse,
    VoiceCommandRequest,
)
from backend.security.auth import verify_api_auth
from backend.services.document_service import document_service
from backend.services.storage_db import storage_db

router = APIRouter()

# Deduplication guard for continuous voice input
_voice_lock = threading.Lock()
_recent_voice: OrderedDict[str, float] = OrderedDict()
_VOICE_DEDUPE_SECONDS = 3.5


def _is_duplicate_voice(transcript: str, utterance_id: str | None) -> bool:
    key = utterance_id or transcript.strip().lower()
    now = time.time()
    with _voice_lock:
        # Prune old entries
        expired = [k for k, ts in _recent_voice.items() if now - ts > _VOICE_DEDUPE_SECONDS]
        for k in expired:
            _recent_voice.pop(k, None)
        if key in _recent_voice:
            return True
        _recent_voice[key] = now
        if len(_recent_voice) > 100:
            _recent_voice.popitem(last=False)
    return False


# --- Centralized NL Command Engine ---
@router.post("/api/command", dependencies=[Depends(verify_api_auth)])
async def execute_nl_command(body: CommandRequest) -> StandardResponse:
    return await intent_engine.process_instruction(
        body.instruction,
        conversation_id=body.conversation_id,
        source=body.source,
        auto_execute=body.auto_execute,
        extra_context=body.context,
    )


# --- Voice Command Input (NO TTS) ---
@router.post("/api/voice/command", dependencies=[Depends(verify_api_auth)])
async def voice_command(body: VoiceCommandRequest) -> StandardResponse:
    transcript = body.transcript.strip()
    if not transcript:
        return StandardResponse(success=False, action_type="voice", result="Empty transcript ignored.", status="cancelled")

    low = transcript.lower().rstrip(".!? ")
    if low in {"stop listening", "stop mic", "stop microphone"}:
        return StandardResponse(
            success=True,
            action_type="stop_listening",
            result="Stopped listening.",
            data={"stop_listening": True, "speech_output": False},
        )

    if _is_duplicate_voice(transcript, body.utterance_id):
        return StandardResponse(
            success=True,
            action_type="voice_duplicate",
            result="",
            data={"duplicate_ignored": True, "speech_output": False},
            status="cancelled",
        )

    res = await intent_engine.process_instruction(
        transcript,
        conversation_id=body.conversation_id,
        source="voice",
        auto_execute=True,
    )
    if isinstance(res.data, dict):
        res.data["speech_output"] = False
    return res


@router.get("/api/voice/status", dependencies=[Depends(verify_api_auth)])
async def voice_status() -> StandardResponse:
    return StandardResponse(
        success=True,
        action_type="voice_status",
        result="Voice input ready (speech output permanently disabled).",
        data={"mode": "input_only", "tts_enabled": False, "auto_speak": False},
    )


# --- Conversations CRUD ---
@router.get("/api/conversations", dependencies=[Depends(verify_api_auth)])
async def list_conversations() -> StandardResponse:
    return StandardResponse(
        success=True,
        action_type="conversations_list",
        result="Conversations retrieved.",
        data={"conversations": storage_db.list_conversations()},
    )


@router.post("/api/conversations", dependencies=[Depends(verify_api_auth)])
async def create_conversation(body: ConversationCreateRequest) -> StandardResponse:
    conv = storage_db.create_conversation(title=body.title)
    return StandardResponse(success=True, action_type="conversation_create", result="Conversation created.", data=conv)


@router.get("/api/conversations/{conversation_id}", dependencies=[Depends(verify_api_auth)])
async def get_conversation(conversation_id: str) -> StandardResponse:
    conv = storage_db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    msgs = storage_db.get_messages(conversation_id, limit=100)
    return StandardResponse(
        success=True,
        action_type="conversation_get",
        result="Conversation retrieved.",
        data={"conversation": conv, "messages": msgs},
    )


@router.delete("/api/conversations/{conversation_id}", dependencies=[Depends(verify_api_auth)])
async def delete_conversation(conversation_id: str) -> StandardResponse:
    deleted = storage_db.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return StandardResponse(success=True, action_type="conversation_delete", result="Conversation deleted.")


@router.post("/api/conversations/{conversation_id}/clear-context", dependencies=[Depends(verify_api_auth)])
async def clear_context(conversation_id: str) -> StandardResponse:
    storage_db.clear_conversation_context(conversation_id)
    return StandardResponse(success=True, action_type="context_clear", result="Conversation context cleared.")


# --- AI Workspace Chat (Normal + SSE Streaming) ---
@router.post("/api/ai/chat", dependencies=[Depends(verify_api_auth)])
async def ai_chat(body: ChatMessageRequest):
    conv = storage_db.get_conversation(body.conversation_id) if body.conversation_id else None
    if not conv:
        conv = storage_db.create_conversation(title=body.message[:60])
    conv_id = conv["id"]

    attachment_context = ""
    if body.attached_file_paths:
        parts: List[str] = []
        for fpath in body.attached_file_paths[:5]:
            try:
                doc = document_service.read_document(fpath, max_chars=12000)
                parts.append(f"[Attached file: {doc['metadata']['name']}]\n{doc['text']}")
            except Exception as exc:
                parts.append(f"[Could not read attachment {fpath}: {exc}]")
        attachment_context = "\n\n".join(parts)

    # If user wants streaming pure chat (no automatic Windows action execution)
    if body.stream and not body.execute_actions:
        return await _stream_groq_reply(conv_id, body.message, attachment_context)

    # Route through centralized Intent Engine so workspace can execute Windows actions AND chat!
    if body.execute_actions and not attachment_context:
        return await intent_engine.process_instruction(
            body.message,
            conversation_id=conv_id,
            source="workspace",
            auto_execute=True,
        )

    # Direct conversational Groq call with optional attached document context
    history = storage_db.get_messages(conv_id, limit=16)
    storage_db.add_message(conv_id, "user", body.message, {"attachments": body.attached_file_paths})

    messages = [{"role": "system", "content": CHAT_SYSTEM_PROMPT}]
    memories = storage_db.list_memories()
    if memories:
        mem_lines = [f"- {m['key']}: {m['value']}" for m in memories[:15]]
        messages.append({"role": "system", "content": "Approved user memories:\n" + "\n".join(mem_lines)})
    for h in history[-12:]:
        if h["role"] in ("user", "assistant"):
            messages.append({"role": h["role"], "content": h["content"]})

    user_prompt = body.message
    if attachment_context:
        user_prompt = f"{body.message}\n\n{attachment_context}"
    messages.append({"role": "user", "content": user_prompt})

    if body.stream:
        return await _stream_prepared(conv_id, messages)

    try:
        res = await groq_client.chat(messages, temperature=0.35, max_tokens=2048)
        reply = res["content"]
        storage_db.add_message(conv_id, "assistant", reply, {"model": res["model"], "latency_ms": res["latency_ms"]})
        return StandardResponse(
            success=True,
            action_type="ai_chat",
            result=reply,
            data={"conversation_id": conv_id, "model": res["model"], "usage": res["usage"], "latency_ms": res["latency_ms"]},
        )
    except GroqAPIError as exc:
        return StandardResponse(
            success=False,
            action_type="ai_chat",
            result=str(exc),
            error=str(exc),
            data={"conversation_id": conv_id, "error_code": exc.code},
            status="failed",
        )


async def _stream_groq_reply(conv_id: str, user_message: str, attachment_context: str):
    history = storage_db.get_messages(conv_id, limit=16)
    storage_db.add_message(conv_id, "user", user_message)
    messages = [{"role": "system", "content": CHAT_SYSTEM_PROMPT}]
    for h in history[-12:]:
        if h["role"] in ("user", "assistant"):
            messages.append({"role": h["role"], "content": h["content"]})
    content = f"{user_message}\n\n{attachment_context}" if attachment_context else user_message
    messages.append({"role": "user", "content": content})
    return await _stream_prepared(conv_id, messages)


async def _stream_prepared(conv_id: str, messages: List[Dict[str, str]]):
    async def event_gen() -> AsyncIterator[str]:
        yield f"data: {json.dumps({'type': 'start', 'conversation_id': conv_id})}\n\n"
        full_parts: List[str] = []
        try:
            async for chunk in groq_client.stream_chat(messages):
                full_parts.append(chunk)
                yield f"data: {json.dumps({'type': 'delta', 'content': chunk})}\n\n"
            final_text = "".join(full_parts)
            storage_db.add_message(conv_id, "assistant", final_text, {"streamed": True})
            yield f"data: {json.dumps({'type': 'done', 'conversation_id': conv_id})}\n\n"
        except GroqAPIError as exc:
            yield f"data: {json.dumps({'type': 'error', 'error': str(exc)})}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")
