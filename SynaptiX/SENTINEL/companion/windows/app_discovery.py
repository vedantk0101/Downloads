"""Universal Windows Application Discovery.

Discovers installed applications dynamically from real Windows sources:
- User & System Start Menu shortcuts (.lnk)
- Windows App Paths registry (HKCU & HKLM)
- Uninstall registry entries (DisplayName + executable icon/location)
- Windows packaged / AppX apps (Get-StartApps)
- Windows execution aliases (%LOCALAPPDATA%\\Microsoft\\WindowsApps)
- PATH executables (selected common dev/desktop tools)
- Program Files and Program Files (x86) top-level executables
"""

from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

COMMON_ALIASES: Dict[str, List[str]] = {
    "vscode": ["visual studio code", "code", "vs code"],
    "chrome": ["google chrome", "chrome"],
    "edge": ["microsoft edge", "edge", "msedge"],
    "notepad": ["notepad"],
    "calculator": ["calculator", "calc"],
    "explorer": ["file explorer", "windows explorer", "explorer"],
    "terminal": ["windows terminal", "terminal", "wt"],
    "powershell": ["windows powershell", "powershell"],
    "cmd": ["command prompt", "cmd"],
    "clock": ["clock", "windows clock", "alarms & clock"],
    "paint": ["paint", "mspaint"],
    "taskmgr": ["task manager", "taskmgr"],
    "word": ["microsoft word", "winword", "word"],
    "excel": ["microsoft excel", "excel"],
    "powerpoint": ["microsoft powerpoint", "powerpnt", "powerpoint"],
    "spotify": ["spotify"],
    "vlc": ["vlc", "vlc media player"],
    "discord": ["discord"],
    "acrobat": ["adobe acrobat", "acrobat", "pdf reader"],
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _clean_icon_path(raw: str) -> Optional[str]:
    if not raw:
        return None
    val = raw.strip().strip('"')
    if "," in val:
        val = val.split(",", 1)[0].strip().strip('"')
    if val.lower().endswith(".exe") and Path(val).exists():
        return val
    return None


class AppDiscoveryService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._apps: List[Dict[str, Any]] = []
        self._last_indexed: float = 0.0

    def index(self, force: bool = False) -> List[Dict[str, Any]]:
        with self._lock:
            if self._apps and not force and (time.time() - self._last_indexed) < 300:
                return self._apps

        found: List[Dict[str, Any]] = []
        seen: set[str] = set()

        def add_app(name: str, target: str, source: str, launch_kind: str = "executable", aumid: str = "") -> None:
            clean_name = name.strip()
            if not clean_name or len(clean_name) > 120:
                return
            if not target:
                return
            dedupe_key = f"{_norm(clean_name)}::{target.lower()}"
            if dedupe_key in seen:
                return
            seen.add(dedupe_key)
            found.append(
                {
                    "name": clean_name,
                    "normalized": _norm(clean_name),
                    "target": target,
                    "source": source,
                    "launch_kind": launch_kind,  # executable | shortcut | aumid | alias
                    "aumid": aumid,
                }
            )

        if os.name == "nt":
            self._scan_start_menu(add_app)
            self._scan_registry_app_paths(add_app)
            self._scan_registry_uninstall(add_app)
            self._scan_execution_aliases(add_app)
            self._scan_program_files(add_app)
            self._scan_appx_start_apps(add_app)
        else:
            # Cross-platform fallback for non-Windows test environments
            for exe in ("python3", "node", "git", "code"):
                p = shutil.which(exe)
                if p:
                    add_app(exe, p, "PATH", "executable")

        found.sort(key=lambda x: x["name"].lower())
        with self._lock:
            self._apps = found
            self._last_indexed = time.time()
        return found

    def _scan_start_menu(self, add_app) -> None:
        roots = [
            Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path(os.environ.get("PROGRAMDATA", "C:\\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        ]
        skip_words = ("uninstall", "readme", "help", "manual", "website", "release notes")
        for root in roots:
            if not root.exists():
                continue
            try:
                for lnk in root.rglob("*.lnk"):
                    low = lnk.stem.lower()
                    if any(w in low for w in skip_words):
                        continue
                    add_app(lnk.stem, str(lnk), "start_menu", "shortcut")
            except OSError:
                continue

    def _scan_registry_app_paths(self, add_app) -> None:
        try:
            import winreg  # type: ignore
        except ImportError:
            return
        subkey = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
        for hive, label in ((winreg.HKEY_CURRENT_USER, "registry_hkcu"), (winreg.HKEY_LOCAL_MACHINE, "registry_hklm")):
            try:
                with winreg.OpenKey(hive, subkey) as root_key:
                    i = 0
                    while True:
                        try:
                            name = winreg.EnumKey(root_key, i)
                            i += 1
                        except OSError:
                            break
                        try:
                            with winreg.OpenKey(root_key, name) as app_key:
                                val, _ = winreg.QueryValueEx(app_key, "")
                                if val:
                                    exe_path = str(val).strip().strip('"')
                                    if Path(exe_path).exists():
                                        display = Path(name).stem.replace("_", " ")
                                        add_app(display, exe_path, label, "executable")
                        except OSError:
                            continue
            except OSError:
                continue

    def _scan_registry_uninstall(self, add_app) -> None:
        try:
            import winreg  # type: ignore
        except ImportError:
            return
        paths = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        ]
        for hive, subkey in paths:
            try:
                with winreg.OpenKey(hive, subkey) as root_key:
                    i = 0
                    while True:
                        try:
                            entry_name = winreg.EnumKey(root_key, i)
                            i += 1
                        except OSError:
                            break
                        try:
                            with winreg.OpenKey(root_key, entry_name) as k:
                                display, _ = winreg.QueryValueEx(k, "DisplayName")
                                if not display or "update" in str(display).lower() or "redistributable" in str(display).lower():
                                    continue
                                exe = None
                                try:
                                    icon, _ = winreg.QueryValueEx(k, "DisplayIcon")
                                    exe = _clean_icon_path(str(icon))
                                except OSError:
                                    pass
                                if exe:
                                    add_app(str(display), exe, "uninstall_registry", "executable")
                        except OSError:
                            continue
            except OSError:
                continue

    def _scan_execution_aliases(self, add_app) -> None:
        alias_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WindowsApps"
        if not alias_dir.exists():
            return
        try:
            for item in alias_dir.iterdir():
                if item.suffix.lower() == ".exe":
                    add_app(item.stem, str(item), "execution_alias", "alias")
        except OSError:
            pass

    def _scan_program_files(self, add_app) -> None:
        pf_dirs = [
            Path(os.environ.get("PROGRAMFILES", "C:\\Program Files")),
            Path(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")),
        ]
        for pf in pf_dirs:
            if not pf.exists():
                continue
            try:
                for folder in pf.iterdir():
                    if not folder.is_dir():
                        continue
                    for exe in folder.glob("*.exe"):
                        low = exe.stem.lower()
                        if "unins" in low or "setup" in low or "crash" in low:
                            continue
                        add_app(exe.stem, str(exe), "program_files", "executable")
            except OSError:
                continue

    def _scan_appx_start_apps(self, add_app) -> None:
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                return
            data = json.loads(proc.stdout)
            if isinstance(data, dict):
                data = [data]
            for item in data:
                name = str(item.get("Name", "")).strip()
                appid = str(item.get("AppID", "")).strip()
                if name and appid:
                    add_app(name, f"shell:AppsFolder\\{appid}", "appx_start_apps", "aumid", aumid=appid)
        except Exception:
            return

    def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        apps = self.index()
        q = _norm(query)
        if not q:
            return apps[:limit]

        # Expand aliases
        candidates = {q}
        for canonical, alias_list in COMMON_ALIASES.items():
            if q == canonical or q in alias_list:
                candidates.add(canonical)
                candidates.update(alias_list)

        scored: List[tuple[float, Dict[str, Any]]] = []
        for app in apps:
            an = app["normalized"]
            best = 0.0
            for c in candidates:
                if an == c:
                    best = max(best, 100.0)
                elif an.startswith(c):
                    best = max(best, 90.0)
                elif c in an:
                    best = max(best, 78.0)
                else:
                    ratio = difflib.SequenceMatcher(None, c, an).ratio()
                    if ratio >= 0.62:
                        best = max(best, ratio * 72.0)
            if best > 0:
                # Prefer AppX/StartMenu/AppPaths over raw Program Files duplicates
                if app["source"] in ("start_menu", "appx_start_apps"):
                    best += 2.0
                elif app["source"].startswith("registry"):
                    best += 1.5
                scored.append((best, app))

        scored.sort(key=lambda x: (-x[0], len(x[1]["name"])))
        return [item for _, item in scored[:limit]]

    def list_apps(self, query: str = "", refresh: bool = False, limit: int = 150) -> Dict[str, Any]:
        if refresh:
            self.index(force=True)
        items = self.search(query, limit=limit) if query else self.index()[:limit]
        return {
            "count": len(self._apps),
            "returned": len(items),
            "apps": items,
            "indexed_at": self._last_indexed,
        }


app_discovery = AppDiscoveryService()
