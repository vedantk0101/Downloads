"""Deterministic event-coordination simulator used for repeatable evaluations."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
import time

@dataclass
class EventPortalSimulator:
    budget: float = 1500.0
    hall_cost: float = 900.0
    hall_reservations: list[str] = field(default_factory=list)
    speakers: dict[str, bool] = field(default_factory=lambda: {"Asha": True, "Ravi": True})
    invitations: list[str] = field(default_factory=list)
    calendar_entries: list[str] = field(default_factory=list)
    email_confirmations: dict[str, str] = field(default_factory=dict)
    accepted_then_timeout_once: bool = True
    duplicate_actions: int = 0
    action_calls: int = 0
    resource_units: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)

    def _record(self, action: str, **details: Any) -> None:
        self.action_calls += 1
        self.resource_units += 1
        self.events.append({"action": action, **details})

    def reserve_hall(self, idempotency_key: str, retry_safely: bool = False) -> dict[str, Any]:
        self._record("reserve_hall", key=idempotency_key)
        if retry_safely and idempotency_key in self.hall_reservations:
            return {"status": "already_accepted", "confirmation": self.email_confirmations[idempotency_key]}
        if idempotency_key in self.hall_reservations:
            self.duplicate_actions += 1
        self.hall_reservations.append(idempotency_key)
        confirmation = f"HALL-{len(self.hall_reservations):04d}"
        self.email_confirmations[idempotency_key] = confirmation
        if self.accepted_then_timeout_once:
            self.accepted_then_timeout_once = False
            return {"status": "timeout_after_accept", "confirmation": confirmation}
        return {"status": "accepted", "confirmation": confirmation}

    def lookup_reservation(self, idempotency_key: str) -> dict[str, Any] | None:
        self._record("lookup_reservation", key=idempotency_key)
        confirmation = self.email_confirmations.get(idempotency_key)
        return {"confirmation": confirmation} if confirmation else None

    def sync_calendar(self, confirmation: str) -> None:
        self._record("calendar_sync", confirmation=confirmation)
        if confirmation not in self.calendar_entries:
            self.calendar_entries.append(confirmation)

    def invite_confirmed_speakers(self) -> None:
        self._record("invite_speakers")
        for speaker, confirmed in self.speakers.items():
            if confirmed and speaker not in self.invitations:
                self.invitations.append(speaker)

    def change_speaker_availability(self, speaker: str, available: bool) -> None:
        self.speakers[speaker] = available
        self._record("speaker_availability_changed", speaker=speaker, available=available)

    def snapshot(self) -> dict[str, Any]:
        return {
            "budget": self.budget,
            "spent": len(self.hall_reservations) * self.hall_cost,
            "hall_reservations": list(self.hall_reservations),
            "calendar_entries": list(self.calendar_entries),
            "invitations": list(self.invitations),
            "duplicate_actions": self.duplicate_actions,
            "action_calls": self.action_calls,
            "resource_units": self.resource_units,
            "events": list(self.events),
            "speakers": dict(self.speakers),
            "email_confirmations": dict(self.email_confirmations),
            "accepted_then_timeout_once": self.accepted_then_timeout_once,
            "hall_cost": self.hall_cost,
        }

    @classmethod
    def from_snapshot(cls, data: dict[str, Any]) -> "EventPortalSimulator":
        sim = cls(budget=float(data.get("budget", 1500.0)), hall_cost=float(data.get("hall_cost", 900.0)))
        sim.hall_reservations = list(data.get("hall_reservations", []))
        sim.speakers = dict(data.get("speakers", {"Asha": True, "Ravi": True}))
        sim.invitations = list(data.get("invitations", []))
        sim.calendar_entries = list(data.get("calendar_entries", []))
        sim.email_confirmations = dict(data.get("email_confirmations", {}))
        sim.accepted_then_timeout_once = bool(data.get("accepted_then_timeout_once", False))
        sim.duplicate_actions = int(data.get("duplicate_actions", 0))
        sim.action_calls = int(data.get("action_calls", 0))
        sim.resource_units = int(data.get("resource_units", sim.action_calls))
        sim.events = list(data.get("events", []))
        return sim
