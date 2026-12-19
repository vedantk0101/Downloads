"""Tests for Groq Intent Engine, error handling, confirmation flow, and voice rules (NO TTS)."""

from __future__ import annotations

import asyncio
import json
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from backend.ai.intent_engine import intent_engine
from backend.ai.groq_client import groq_client
from backend.config import settings
from backend.routes.ai_routes import _is_duplicate_voice
from backend.schemas.actions import ActionType, ProposedAction
from backend.security.audit import emergency_stop


class TestIntentEngineAndVoice(unittest.TestCase):
    def tearDown(self) -> None:
        emergency_stop.reset()

    def test_unconfigured_groq_fails_honestly(self):
        orig_key = settings.groq_api_key
        settings.groq_api_key = ""
        try:
            res = asyncio.run(intent_engine.process_instruction("Open Calculator"))
            self.assertFalse(res.success)
            self.assertEqual(res.status, "failed")
            self.assertIn("GROQ_API_KEY", res.result)
        finally:
            settings.groq_api_key = orig_key

    def test_mocked_groq_structured_intent_and_clarification(self):
        mock_reply = {
            "content": json.dumps({
                "understood_intent": "User wants to work on a website without specifying project",
                "assistant_reply": "",
                "needs_clarification": True,
                "clarification_question": "Which website project folder should I open?",
                "confidence": 0.65,
                "actions": [],
                "follow_up_context": {"topic": "website"},
            }),
            "model": "openai/gpt-oss-120b",
            "usage": {},
            "latency_ms": 120.0,
        }
        with patch.object(groq_client, "chat", new=AsyncMock(return_value=mock_reply)):
            res = asyncio.run(intent_engine.process_instruction("I need to work on a website"))
        self.assertTrue(res.success)
        self.assertEqual(res.status, "clarification_needed")
        self.assertIn("project folder", res.result)

    def test_mocked_groq_delete_requires_confirmation(self):
        action = ProposedAction(
            action_type=ActionType.FILE_DELETE,
            parameters={"path": "C:\\Users\\Demo\\Documents\\important.docx"},
            description="Delete important.docx",
        )
        res = asyncio.run(intent_engine.execute_action(action, source="workspace", confirmed=False))
        self.assertTrue(res.success)
        self.assertEqual(res.status, "confirmation_required")
        self.assertIsNotNone(res.confirmation_id)

    def test_emergency_stop_blocks_command_engine(self):
        emergency_stop.trigger("test stop")
        res = asyncio.run(intent_engine.process_instruction("Open Google"))
        self.assertFalse(res.success)
        self.assertEqual(res.status, "cancelled")

    def test_voice_duplicate_suppression(self):
        self.assertFalse(_is_duplicate_voice("Open Calculator unique test 1", None))
        self.assertTrue(_is_duplicate_voice("open calculator unique test 1", None))

    def test_no_tts_anywhere_in_source(self):
        """Strict requirement: ZERO text-to-speech or automatic speech output."""
        project_root = Path(__file__).resolve().parent.parent
        forbidden = ("speechSynthesis", "SpeechSynthesisUtterance", "pyttsx3", "gTTS", "edge_tts")
        for folder in ("backend", "companion", "frontend/src"):
            for path in (project_root / folder).rglob("*"):
                if path.suffix not in {".py", ".js", ".jsx", ".ts", ".tsx"}:
                    continue
                content = path.read_text(encoding="utf-8", errors="ignore")
                for term in forbidden:
                    self.assertNotIn(term, content, f"Forbidden TTS symbol '{term}' found in {path}")


if __name__ == "__main__":
    unittest.main()
