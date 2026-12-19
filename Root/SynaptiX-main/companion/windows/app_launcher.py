"""Safe Windows application launcher with verification."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from typing import Any, Dict, List, Optional

from companion.security import detect_shell_injection
from companion.windows.app_discovery import app_discovery


class AppLauncher:
    def launch(self, query: str, args: Optional[List[str]] = None) -> Dict[str, Any]:
        args = [str(a) for a in (args or []) if a is not None]
        for a in args:
            if detect_shell_injection(a):
                return {"success": False, "message": "Rejected unsafe application argument."}
        if not query or not query.strip():
            return {"success": False, "message": "Application name is required."}

        # Check PATH directly first for developer CLI/editor shortcuts (e.g. "code")
        matches = app_discovery.search(query, limit=5)
        if not matches:
            # Try refreshing index once before reporting not found
            app_discovery.index(force=True)
            matches = app_discovery.search(query, limit=5)

        if not matches:
            path_bin = shutil.which(query.strip())
            if path_bin:
                matches = [
                    {
                        "name": query.strip(),
                        "target": path_bin,
                        "source": "PATH",
                        "launch_kind": "executable",
                        "aumid": "",
                    }
                ]

        if not matches:
            return {
                "success": False,
                "message": f"Application '{query}' was not found among installed Windows applications.",
                "matches": [],
            }

        chosen = matches[0]
        target = chosen["target"]
        kind = chosen["launch_kind"]
        name = chosen["name"]

        try:
            if os.name == "nt":
                if kind == "aumid":
                    subprocess.Popen(["explorer.exe", target], shell=False)
                elif kind == "shortcut":
                    if args:
                        subprocess.Popen(["explorer.exe", target] + args, shell=False)
                    else:
                        os.startfile(target)  # type: ignore[attr-defined]
                else:
                    if args:
                        subprocess.Popen([target] + args, shell=False)
                    else:
                        os.startfile(target)  # type: ignore[attr-defined]
            else:
                subprocess.Popen([target] + args, shell=False)
        except OSError as exc:
            return {
                "success": False,
                "app_name": name,
                "target": target,
                "message": f"Failed to launch {name}: {exc}",
            }

        time.sleep(0.25)
        return {
            "success": True,
            "app_name": name,
            "target": target,
            "source": chosen["source"],
            "launch_kind": kind,
            "alternatives": [m["name"] for m in matches[1:4]],
            "message": f"{name} opened.",
        }


app_launcher = AppLauncher()
