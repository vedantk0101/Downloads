"""Browser automation controller (Playwright when installed + system browser fallback)."""

from __future__ import annotations

import threading
import webbrowser
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

from companion.config import companion_settings
from companion.security import CompanionSecurityError, validate_companion_url

try:
    from playwright.sync_api import sync_playwright  # type: ignore

    HAS_PLAYWRIGHT = True
except ImportError:
    sync_playwright = None
    HAS_PLAYWRIGHT = False


def _validate_http_url(url: str) -> str:
    return validate_companion_url(url, allow_chrome_newtab=False)


def _ssrf_route_handler(route) -> None:
    try:
        validate_companion_url(route.request.url, allow_chrome_newtab=False)
        route.continue_()
    except CompanionSecurityError:
        route.abort("blockedbyclient")


class BrowserController:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pw = None
        self._browser = None
        self._context = None
        self._pages: List[Any] = []
        self._active_idx = 0
        self._history: List[str] = []

    def status(self) -> Dict[str, Any]:
        return {
            "playwright_available": HAS_PLAYWRIGHT,
            "session_active": self._browser is not None,
            "tab_count": len(self._pages),
            "active_url": self._pages[self._active_idx].url if self._pages and 0 <= self._active_idx < len(self._pages) else None,
            "recent_urls": self._history[-10:],
        }

    def _ensure_page(self):
        if not HAS_PLAYWRIGHT:
            raise RuntimeError("Playwright is not installed. Install with `pip install playwright && playwright install chromium`.")
        if self._pw is None:
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch(headless=companion_settings.headless_browser)
            self._context = self._browser.new_context()
            self._context.route("**/*", _ssrf_route_handler)
        if not self._pages:
            page = self._context.new_page()
            self._pages.append(page)
            self._active_idx = 0
        return self._pages[self._active_idx]

    def execute(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = str(payload.get("action", "open_url")).lower().strip()
        url = payload.get("url")
        query = payload.get("query")
        use_playwright = bool(payload.get("use_playwright", True)) and HAS_PLAYWRIGHT

        if action == "search":
            q = str(query or "").strip()
            if not q:
                return {"success": False, "message": "Search query is required."}
            target = f"https://www.google.com/search?q={quote_plus(q)}"
            return self._open(target, use_playwright=use_playwright, message=f"Opened Google search for '{q}'.")

        if action == "open_url":
            if not url:
                return {"success": False, "message": "URL is required."}
            target = _validate_http_url(str(url))
            return self._open(target, use_playwright=use_playwright, message=f"Opened {target}.")

        if action == "status":
            return {"success": True, **self.status(), "message": "Browser status retrieved."}

        if not HAS_PLAYWRIGHT:
            return {
                "success": False,
                "message": f"Browser action '{action}' requires Playwright (`pip install playwright && playwright install chromium`). Opening URLs and Google searches work via your default browser.",
            }

        with self._lock:
            page = self._ensure_page()
            try:
                if action == "back":
                    page.go_back()
                    return {"success": True, "url": page.url, "message": "Navigated back."}
                if action == "forward":
                    page.go_forward()
                    return {"success": True, "url": page.url, "message": "Navigated forward."}
                if action == "refresh":
                    page.reload()
                    return {"success": True, "url": page.url, "message": "Refreshed page."}
                if action == "new_tab":
                    new_page = self._context.new_page()
                    if url:
                        new_page.goto(_validate_http_url(str(url)), wait_until="domcontentloaded", timeout=20000)
                    self._pages.append(new_page)
                    self._active_idx = len(self._pages) - 1
                    return {"success": True, "tab_count": len(self._pages), "url": new_page.url, "message": "Opened new tab."}
                if action == "close_tab":
                    idx = payload.get("tab_index")
                    target_idx = int(idx) if idx is not None else self._active_idx
                    if 0 <= target_idx < len(self._pages):
                        self._pages[target_idx].close()
                        self._pages.pop(target_idx)
                        self._active_idx = max(0, len(self._pages) - 1)
                        return {"success": True, "tab_count": len(self._pages), "message": "Closed tab."}
                    return {"success": False, "message": "Invalid tab index."}
                if action == "list_tabs":
                    tabs = [{"index": i, "url": p.url, "title": p.title()} for i, p in enumerate(self._pages)]
                    return {"success": True, "tabs": tabs, "active_index": self._active_idx, "message": f"{len(tabs)} open tab(s)."}
                if action == "read_page":
                    title = page.title()
                    text = page.inner_text("body")[:12000]
                    return {"success": True, "url": page.url, "title": title, "text": text, "message": f"Read page '{title}'."}
                if action == "find_in_page":
                    needle = str(query or "").strip().lower()
                    body = page.inner_text("body")
                    matches = [line.strip()[:250] for line in body.splitlines() if needle in line.lower()][:25]
                    return {"success": True, "query": needle, "matches": matches, "message": f"Found {len(matches)} match(es) on page."}
                if action == "click":
                    sel = str(payload.get("selector", "")).strip()
                    if not sel:
                        return {"success": False, "message": "Selector is required to click."}
                    page.locator(sel).first.click(timeout=5000)
                    return {"success": True, "url": page.url, "message": f"Clicked element '{sel}'."}
                if action == "type":
                    sel = str(payload.get("selector", "")).strip()
                    text = str(payload.get("text", ""))
                    if not sel:
                        return {"success": False, "message": "Selector is required to type."}
                    page.locator(sel).first.fill(text, timeout=5000)
                    return {"success": True, "message": f"Entered text into '{sel}'."}
            except Exception as exc:
                return {"success": False, "message": f"Browser action '{action}' failed: {exc}"}

        return {"success": False, "message": f"Unsupported browser action: {action}"}

    def _open(self, target: str, *, use_playwright: bool, message: str) -> Dict[str, Any]:
        self._history.append(target)
        if use_playwright:
            with self._lock:
                try:
                    page = self._ensure_page()
                    page.goto(target, wait_until="domcontentloaded", timeout=20000)
                    return {"success": True, "url": target, "engine": "playwright", "message": message}
                except Exception as exc:
                    return {"success": False, "url": target, "message": f"Playwright navigation failed: {exc}"}
        ok = webbrowser.open(target, new=2)
        return {
            "success": bool(ok),
            "url": target,
            "engine": "system_browser",
            "message": message if ok else f"Could not open default browser for {target}.",
        }


browser_controller = BrowserController()
