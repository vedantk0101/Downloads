"""Groq API OpenAI-compatible API client.

Supports:
- Standard chat completions
- Structured JSON intent extraction
- Server-Sent Events (SSE) streaming
- Retries, timeouts, rate-limit handling, and safe error reporting
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, AsyncIterator, Dict, List, Optional

import requests

from backend.config import settings
from backend.security.auth import redact_secrets


class GroqAPIError(RuntimeError):
    """Raised when Groq inference fails due to config, network, rate limit, or API errors."""

    def __init__(self, message: str, *, code: str = "groq_error", retryable: bool = False) -> None:
        super().__init__(redact_secrets(message))
        self.code = code
        self.retryable = retryable


class GroqClient:
    def _ensure_configured(self) -> None:
        if not settings.groq_configured:
            raise GroqAPIError(
                "Groq API is not configured. Set GROQ_API_KEY, GROQ_BASE_URL, and GROQ_MODEL in .env or Settings.",
                code="not_configured",
                retryable=False,
            )

    def _endpoint(self) -> str:
        return f"{settings.groq_base_url.rstrip('/')}/chat/completions"

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {settings.groq_api_key}",
            "Content-Type": "application/json",
        }

    def _sync_chat(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        self._ensure_configured()
        payload: Dict[str, Any] = {
            "model": model or settings.groq_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        attempts = max(1, settings.groq_max_retries + 1)
        last_exc: Optional[Exception] = None

        for attempt in range(attempts):
            started = time.perf_counter()
            try:
                resp = requests.post(
                    self._endpoint(),
                    headers=self._headers(),
                    json=payload,
                    timeout=settings.groq_timeout_seconds,
                )
            except requests.exceptions.Timeout as exc:
                last_exc = GroqAPIError(
                    f"Groq API request timed out after {settings.groq_timeout_seconds}s.",
                    code="timeout",
                    retryable=True,
                )
            except requests.exceptions.ConnectionError as exc:
                last_exc = GroqAPIError(
                    "Could not reach Groq API. Check your internet connection and GROQ_BASE_URL.",
                    code="network_error",
                    retryable=True,
                )
            except requests.exceptions.RequestException as exc:
                last_exc = GroqAPIError(f"Groq network error: {exc}", code="network_error", retryable=False)
            else:
                latency_ms = round((time.perf_counter() - started) * 1000, 1)
                if resp.status_code == 200:
                    try:
                        data = resp.json()
                        choice = data["choices"][0]
                        content = choice["message"]["content"]
                        return {
                            "content": content,
                            "model": data.get("model", payload["model"]),
                            "usage": data.get("usage", {}),
                            "latency_ms": latency_ms,
                        }
                    except (KeyError, IndexError, ValueError) as exc:
                        raise GroqAPIError(
                            f"Invalid response structure from Groq API: {exc}",
                            code="invalid_response",
                            retryable=False,
                        ) from exc

                if resp.status_code == 429:
                    last_exc = GroqAPIError(
                        "Groq API rate limit reached. Please wait a moment and try again.",
                        code="rate_limit",
                        retryable=True,
                    )
                elif resp.status_code in (401, 403):
                    raise GroqAPIError(
                        "Groq API authentication failed. Verify your GROQ_API_KEY and model access in Groq API.",
                        code="auth_error",
                        retryable=False,
                    )
                elif resp.status_code >= 500:
                    last_exc = GroqAPIError(
                        f"Groq service temporarily unavailable (HTTP {resp.status_code}).",
                        code="server_error",
                        retryable=True,
                    )
                else:
                    body = ""
                    try:
                        err = resp.json()
                        body = err.get("error", {}).get("message") or str(err)
                    except ValueError:
                        body = resp.text[:400]
                    # Some models reject response_format json_object; retry without it once
                    if json_mode and "response_format" in payload and "response_format" in body.lower():
                        payload.pop("response_format", None)
                        continue
                    raise GroqAPIError(
                        f"Groq API error (HTTP {resp.status_code}): {body}",
                        code="api_error",
                        retryable=False,
                    )

            if attempt < attempts - 1 and isinstance(last_exc, GroqAPIError) and last_exc.retryable:
                time.sleep(0.8 * (attempt + 1))
                continue
            break

        assert last_exc is not None
        raise last_exc

    async def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await asyncio.to_thread(
            self._sync_chat,
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
            model=model,
        )

    async def stream_chat(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.3,
        max_tokens: int = 2048,
        model: Optional[str] = None,
    ) -> AsyncIterator[str]:
        self._ensure_configured()
        payload: Dict[str, Any] = {
            "model": model or settings.groq_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        queue: asyncio.Queue[Optional[tuple[str, Any]]] = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def _worker() -> None:
            try:
                with requests.post(
                    self._endpoint(),
                    headers=self._headers(),
                    json=payload,
                    timeout=settings.groq_timeout_seconds,
                    stream=True,
                ) as resp:
                    if resp.status_code != 200:
                        msg = f"Groq streaming error (HTTP {resp.status_code}): {resp.text[:300]}"
                        loop.call_soon_threadsafe(queue.put_nowait, ("error", GroqAPIError(msg)))
                        return
                    for raw_line in resp.iter_lines(decode_unicode=True):
                        if not raw_line:
                            continue
                        line = raw_line.strip()
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                            delta = chunk["choices"][0].get("delta", {}).get("content", "")
                            if delta:
                                loop.call_soon_threadsafe(queue.put_nowait, ("chunk", delta))
                        except (ValueError, KeyError, IndexError):
                            continue
            except Exception as exc:
                loop.call_soon_threadsafe(queue.put_nowait, ("error", GroqAPIError(f"Groq stream failed: {exc}")))
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)

        task = asyncio.create_task(asyncio.to_thread(_worker))
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                kind, value = item
                if kind == "error":
                    raise value
                yield value
        finally:
            await task

    async def test_connection(self) -> Dict[str, Any]:
        started = time.perf_counter()
        res = await self.chat(
            [{"role": "user", "content": "Reply with OK."}],
            temperature=0.0,
            max_tokens=16,
        )
        return {
            "ok": True,
            "model": res["model"],
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "reply": res["content"].strip(),
        }


groq_client = GroqClient()
