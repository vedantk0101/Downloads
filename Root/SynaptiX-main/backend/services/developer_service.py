"""Safe Developer Tools service.

Discovers installed runtimes/editors, inspects project workspaces,
and executes ONLY allowlisted commands without shell=True.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List

from backend.security.validator import (
    ALLOWED_DEV_COMMANDS,
    SecurityValidationError,
    validate_dev_command,
    validate_file_path,
)

TOOLCHAIN_PROBES = [
    ("python", "Python", ["python", "--version"]),
    ("node", "Node.js", ["node", "--version"]),
    ("npm", "npm", ["npm", "--version"]),
    ("git", "Git", ["git", "--version"]),
    ("java", "Java", ["java", "-version"]),
    ("javac", "Java Compiler", ["javac", "-version"]),
    ("gcc", "GCC (C)", ["gcc", "--version"]),
    ("g++", "G++ (C++)", ["g++", "--version"]),
    ("go", "Go", ["go", "version"]),
    ("rustc", "Rust", ["rustc", "--version"]),
    ("dotnet", ".NET SDK", ["dotnet", "--version"]),
]

EDITOR_PROBES = [
    ("vscode", "Visual Studio Code", ["code"]),
    ("cursor", "Cursor", ["cursor"]),
    ("pycharm", "PyCharm", ["pycharm", "pycharm64"]),
    ("notepadpp", "Notepad++", ["notepad++"]),
    ("wt", "Windows Terminal", ["wt"]),
]


def _resolve_python() -> str:
    candidates = [
        shutil.which("python"),
        shutil.which("python3"),
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Python" / "bin" / "python.exe"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return "python"


class DeveloperService:
    def discover_tools(self) -> Dict[str, Any]:
        languages: List[Dict[str, Any]] = []
        for key, label, cmd in TOOLCHAIN_PROBES:
            exe = _resolve_python() if key == "python" else shutil.which(cmd[0])
            if not exe:
                languages.append({"id": key, "name": label, "installed": False, "version": None, "path": None})
                continue
            try:
                full_cmd = [exe] + cmd[1:]
                proc = subprocess.run(full_cmd, capture_output=True, text=True, timeout=5, check=False)
                raw = (proc.stdout or proc.stderr or "").strip().splitlines()
                version = raw[0][:120] if raw else "installed"
                languages.append({"id": key, "name": label, "installed": True, "version": version, "path": exe})
            except Exception as exc:
                languages.append({"id": key, "name": label, "installed": True, "version": f"found ({exc})", "path": exe})

        editors: List[Dict[str, Any]] = []
        for key, label, bins in EDITOR_PROBES:
            found = None
            for b in bins:
                found = shutil.which(b)
                if found:
                    break
            editors.append({"id": key, "name": label, "installed": bool(found), "path": found})

        return {
            "languages": languages,
            "editors": editors,
            "allowlisted_commands": [
                {"key": k, "label": v["label"], "requires_confirm": v["requires_confirm"]}
                for k, v in ALLOWED_DEV_COMMANDS.items()
            ],
        }

    def inspect_project(self, raw_path: str) -> Dict[str, Any]:
        project = validate_file_path(raw_path, allow_nonexistent=False, write_operation=False)
        if not project.is_dir():
            raise ValueError(f"Expected a project folder: {project}")

        markers = {
            "package.json": "Node.js / JavaScript",
            "tsconfig.json": "TypeScript",
            "vite.config.js": "Vite",
            "vite.config.ts": "Vite (TypeScript)",
            "pyproject.toml": "Python",
            "requirements.txt": "Python",
            "Cargo.toml": "Rust",
            "go.mod": "Go",
            "pom.xml": "Java (Maven)",
            "build.gradle": "Java (Gradle)",
            "CMakeLists.txt": "C / C++ (CMake)",
            ".git": "Git Repository",
        }
        detected: List[str] = []
        files: List[str] = []
        for entry in sorted(project.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:80]:
            files.append(entry.name + ("/" if entry.is_dir() else ""))
            if entry.name in markers:
                tech = markers[entry.name]
                if tech not in detected:
                    detected.append(tech)

        scripts: Dict[str, str] = {}
        pkg = project / "package.json"
        if pkg.exists():
            try:
                data = json.loads(pkg.read_text(encoding="utf-8", errors="ignore"))
                scripts = data.get("scripts", {})
            except ValueError:
                pass

        return {
            "name": project.name,
            "path": str(project),
            "detected_stack": detected,
            "top_level_entries": files,
            "npm_scripts": scripts,
        }

    def run_allowlisted_command(self, project_path: str, command_key: str, extra_args: List[str] | None = None) -> Dict[str, Any]:
        cwd = validate_file_path(project_path, allow_nonexistent=False, write_operation=False)
        if not cwd.is_dir():
            raise SecurityValidationError(f"Project path is not a directory: {cwd}")
        cmd, requires_confirm, label = validate_dev_command(command_key, extra_args or [])

        # Replace generic binary names with resolved path for Windows reliability
        if cmd[0] == "python":
            cmd[0] = _resolve_python()
        elif os.name == "nt" and cmd[0] in {"npm", "npx"}:
            resolved = shutil.which(cmd[0])
            if resolved:
                cmd[0] = resolved

        started = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                timeout=120,
                shell=False,
                check=False,
            )
        except FileNotFoundError as exc:
            raise RuntimeError(f"Required executable not found for '{command_key}': {cmd[0]}") from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"Command '{label}' timed out after 120 seconds.") from exc

        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        return {
            "command_key": command_key,
            "label": label,
            "command": " ".join(cmd),
            "cwd": str(cwd),
            "exit_code": proc.returncode,
            "success": proc.returncode == 0,
            "duration_ms": elapsed_ms,
            "stdout": proc.stdout[-15000:],
            "stderr": proc.stderr[-8000:],
            "requires_confirm": requires_confirm,
        }


developer_service = DeveloperService()
