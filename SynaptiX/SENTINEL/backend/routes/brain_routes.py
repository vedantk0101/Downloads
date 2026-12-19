"""Brain workspace: searchable conversation and operational activity timeline."""
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from typing import Any, Dict

from backend.security.auth import verify_api_auth
from backend.services.storage_db import storage_db

router = APIRouter()


class BrainEventRequest(BaseModel):
    event_type: str = Field(default="ui_interaction", max_length=80)
    label: str = Field(default="UI interaction", max_length=160)
    page: str = Field(default="unknown", max_length=80)
    metadata: Dict[str, Any] = Field(default_factory=dict)


@router.get("/api/brain/overview", dependencies=[Depends(verify_api_auth)])
async def brain_overview(limit: int = Query(default=150, ge=1, le=500), query: str = ""):
    conversations = storage_db.list_conversations(limit=100)
    activity = storage_db.list_activity(limit=limit)
    if query.strip():
        q = query.strip().lower()
        conversations = [c for c in conversations if q in c.get("title", "").lower()]
        activity = [a for a in activity if q in (a.get("summary", "") + " " + a.get("action_type", "") + " " + a.get("source", "")).lower()]
    return {
        "success": True,
        "action_type": "brain_overview",
        "result": "Brain data retrieved.",
        "data": {
            "conversations": conversations,
            "activity": activity,
            "counts": {
                "conversations": len(conversations),
                "messages": sum(int(c.get("message_count", 0)) for c in conversations),
                "events": len(activity),
                "api_calls": sum(1 for a in activity if a.get("action_type") == "api_request"),
                "ui_interactions": sum(1 for a in activity if a.get("action_type") == "ui_click"),
            },
        },
    }


@router.post("/api/brain/events", dependencies=[Depends(verify_api_auth)])
async def record_brain_event(body: BrainEventRequest):
    # Only short UI labels and metadata are accepted. Do not send form values,
    # message bodies, credentials, or other sensitive content from the browser.
    item = storage_db.log_activity(
        action_type=body.event_type,
        source="ui",
        status="recorded",
        summary=f"{body.label} · {body.page}",
        data={"page": body.page, "metadata": body.metadata},
    )
    return {"success": True, "action_type": "brain_event", "data": item}
