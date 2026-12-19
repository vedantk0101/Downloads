"""Secure HTTP client to communicate with the local Windows Companion service."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional

import requests

from backend.config import settings


class CompanionUnavailableError(RuntimeError):
    """Raised when the Windows Companion cannot be reached or returned an error."""


class CompanionClient:
    def __init__(self) -> None:
        self.base_url = settings.companion_url.rstrip("/")

    def _headers(self, extra_headers: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers = {
            "X-Companion-Token": settings.companion_token,
            "Content-Type": "application/json",
        }
        if extra_headers:
            headers.update(extra_headers)
        return headers

    def _sync_request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        req_timeout = timeout or settings.companion_timeout_seconds
        try:
            resp = requests.request(
                method,
                url,
                headers=self._headers(extra_headers),
                params=params,
                json=json_body,
                timeout=req_timeout,
            )
        except requests.exceptions.ConnectionError as exc:
            raise CompanionUnavailableError(
                f"Windows Companion is offline at {self.base_url}. Start the companion service to enable Windows actions."
            ) from exc
        except requests.exceptions.Timeout as exc:
            raise CompanionUnavailableError(f"Windows Companion timed out on {path}.") from exc
        except requests.exceptions.RequestException as exc:
            raise CompanionUnavailableError(f"Windows Companion request failed: {exc}") from exc

        try:
            data = resp.json()
        except ValueError:
            data = {"raw": resp.text}

        if resp.status_code >= 400:
            detail = data.get("detail") or data.get("error") or resp.text
            raise CompanionUnavailableError(f"Companion error ({resp.status_code}): {detail}")
        return data

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        return await asyncio.to_thread(
            self._sync_request,
            method,
            path,
            params=params,
            json_body=json_body,
            timeout=timeout,
            extra_headers=extra_headers,
        )

    async def health(self) -> Dict[str, Any]:
        try:
            return await self.request("GET", "/health", timeout=3.0)
        except CompanionUnavailableError as exc:
            return {"status": "offline", "error": str(exc)}

    async def get(self, path: str, params: Optional[Dict[str, Any]] = None, timeout: Optional[float] = None) -> Dict[str, Any]:
        return await self.request("GET", path, params=params, timeout=timeout)

    async def post(
        self,
        path: str,
        json_body: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        return await self.request("POST", path, json_body=json_body or {}, timeout=timeout, extra_headers=extra_headers)


companion_client = CompanionClient()
