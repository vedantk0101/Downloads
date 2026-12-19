"""Comprehensive Windows File & Folder Intelligence Service."""

from __future__ import annotations

import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from companion.security import validate_companion_path

FILE_TYPE_EXTENSIONS: Dict[str, set[str]] = {
    "pdf": {".pdf"},
    "presentation": {".ppt", ".pptx", ".odp", ".key"},
    "document": {".doc", ".docx", ".pdf", ".txt", ".rtf", ".odt", ".md"},
    "spreadsheet": {".xls", ".xlsx", ".csv", ".ods"},
    "image": {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".tiff"},
    "code": {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".c", ".cpp", ".h", ".cs", ".go", ".rs", ".html", ".css", ".json"},
    "video": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm"},
    "audio": {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg"},
}

SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", ".venv", "venv", "appdata",
    "$recycle.bin", "system volume information", "windows", "winsxs",
}


def default_search_roots() -> List[Path]:
    home = Path.home()
    candidates = [
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
        home / "Pictures",
        home / "Videos",
        home / "Music",
        home / "OneDrive",
        home / "OneDrive" / "Documents",
        home / "OneDrive" / "Desktop",
        home,
    ]
    seen: set[str] = set()
    roots: List[Path] = []
    for p in candidates:
        try:
            if p.exists():
                key = str(p.resolve()).lower()
                if key not in seen:
                    seen.add(key)
                    roots.append(p.resolve())
        except OSError:
            continue
    return roots


def _entry_meta(p: Path) -> Dict[str, Any]:
    try:
        st = p.stat()
        mtime = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat()
        ctime = datetime.fromtimestamp(st.st_ctime, tz=timezone.utc).isoformat()
        size = 0 if p.is_dir() else st.st_size
    except OSError:
        mtime, ctime, size = "", "", 0
    return {
        "name": p.name,
        "path": str(p),
        "parent": str(p.parent),
        "is_dir": p.is_dir(),
        "extension": p.suffix.lower() if not p.is_dir() else "",
        "size_bytes": size,
        "modified_at": mtime,
        "created_at": ctime,
    }


class FileManager:
    def quick_locations(self) -> List[Dict[str, str]]:
        home = Path.home()
        locs = []
        for label, p in [
            ("Desktop", home / "Desktop"),
            ("Documents", home / "Documents"),
            ("Downloads", home / "Downloads"),
            ("Pictures", home / "Pictures"),
            ("Videos", home / "Videos"),
            ("Music", home / "Music"),
            ("OneDrive", home / "OneDrive"),
            ("User Home", home),
        ]:
            if p.exists():
                locs.append({"label": label, "path": str(p)})
        return locs

    def list_dir(self, raw_path: str, limit: int = 200) -> Dict[str, Any]:
        target = validate_companion_path(raw_path, allow_nonexistent=False)
        if not target.exists() or not target.is_dir():
            return {"success": False, "error": f"Folder not found: {target}", "entries": []}
        entries: List[Dict[str, Any]] = []
        try:
            for item in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:limit]:
                entries.append(_entry_meta(item))
        except PermissionError as exc:
            return {"success": False, "error": f"Access denied: {exc}", "entries": []}
        return {"success": True, "path": str(target), "parent": str(target.parent), "entries": entries}

    def search(
        self,
        query: str = "",
        *,
        extension: Optional[str] = None,
        file_type: Optional[str] = None,
        modified_days: Optional[int] = None,
        folder_only: bool = False,
        roots: Optional[List[str]] = None,
        limit: int = 30,
        max_depth: int = 4,
    ) -> Dict[str, Any]:
        q_lower = query.strip().lower()
        ext_filter: Optional[set[str]] = None
        if extension:
            e = extension.strip().lower()
            ext_filter = {e if e.startswith(".") else "." + e}
        elif file_type:
            ext_filter = FILE_TYPE_EXTENSIONS.get(file_type.strip().lower())

        cutoff = time.time() - (modified_days * 86400) if modified_days and modified_days > 0 else None

        search_roots = (
            [validate_companion_path(r, allow_nonexistent=False) for r in roots]
            if roots
            else default_search_roots()
        )

        results: List[Dict[str, Any]] = []
        seen: set[str] = set()
        scanned = 0
        max_scan = 25000

        for root in search_roots:
            root_depth = len(root.parts)
            for dirpath, dirnames, filenames in os.walk(root):
                cur = Path(dirpath)
                if len(cur.parts) - root_depth >= max_depth:
                    dirnames[:] = []
                else:
                    dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS and not d.startswith(".")]

                for dname in dirnames:
                    scanned += 1
                    if scanned > max_scan:
                        break
                    if ext_filter:
                        continue
                    if q_lower and q_lower not in dname.lower():
                        continue
                    fp = cur / dname
                    key = str(fp).lower()
                    if key in seen:
                        continue
                    if cutoff:
                        try:
                            if fp.stat().st_mtime < cutoff:
                                continue
                        except OSError:
                            continue
                    seen.add(key)
                    results.append(_entry_meta(fp))

                if not folder_only:
                    for fname in filenames:
                        scanned += 1
                        if scanned > max_scan:
                            break
                        fp = cur / fname
                        if q_lower and q_lower not in fname.lower():
                            continue
                        if ext_filter and fp.suffix.lower() not in ext_filter:
                            continue
                        if cutoff:
                            try:
                                if fp.stat().st_mtime < cutoff:
                                    continue
                            except OSError:
                                continue
                        key = str(fp).lower()
                        if key in seen:
                            continue
                        seen.add(key)
                        results.append(_entry_meta(fp))

                if scanned > max_scan or len(results) >= limit * 3:
                    break

        results.sort(key=lambda x: (x["modified_at"] or ""), reverse=True)
        return {
            "query": query,
            "scanned_entries": scanned,
            "count": len(results[:limit]),
            "results": results[:limit],
        }

    def open_path(self, raw_path: str) -> Dict[str, Any]:
        target = validate_companion_path(raw_path, allow_nonexistent=False)
        if not target.exists():
            return {"success": False, "message": f"Path does not exist: {target}"}
        try:
            if os.name == "nt":
                os.startfile(str(target))  # type: ignore[attr-defined]
            else:
                return {"success": False, "message": "Opening with Windows default associations requires Windows."}
        except OSError as exc:
            return {"success": False, "message": f"Failed to open {target.name}: {exc}"}
        return {"success": True, "path": str(target), "message": f"Opened {target.name}."}

    def copy(self, src_raw: str, dst_raw: str, overwrite: bool = False) -> Dict[str, Any]:
        src = validate_companion_path(src_raw, allow_nonexistent=False)
        dst = validate_companion_path(dst_raw, allow_nonexistent=True)
        if not src.exists():
            raise FileNotFoundError(f"Source does not exist: {src}")
        if dst.exists() and dst.is_dir():
            dst = dst / src.name
        if dst.exists() and not overwrite:
            raise FileExistsError(f"Destination already exists: {dst}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=overwrite)
        else:
            shutil.copy2(src, dst)
        return {"success": True, "source": str(src), "destination": str(dst), "message": f"Copied {src.name} to {dst}."}

    def move(self, src_raw: str, dst_raw: str) -> Dict[str, Any]:
        src = validate_companion_path(src_raw, allow_nonexistent=False)
        dst = validate_companion_path(dst_raw, allow_nonexistent=True)
        if not src.exists():
            raise FileNotFoundError(f"Source does not exist: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        final_dst = shutil.move(str(src), str(dst))
        return {"success": True, "source": str(src), "destination": str(final_dst), "message": f"Moved {src.name} to {final_dst}."}

    def rename(self, src_raw: str, new_name: str) -> Dict[str, Any]:
        src = validate_companion_path(src_raw, allow_nonexistent=False)
        if not src.exists():
            raise FileNotFoundError(f"Path does not exist: {src}")
        if not new_name or "/" in new_name or "\\" in new_name or ".." in new_name:
            raise ValueError("Invalid new name.")
        dst = src.parent / new_name.strip()
        if dst.exists():
            raise FileExistsError(f"A file or folder named '{new_name}' already exists.")
        src.rename(dst)
        return {"success": True, "old_path": str(src), "new_path": str(dst), "message": f"Renamed {src.name} to {dst.name}."}

    def mkdir(self, raw_path: str) -> Dict[str, Any]:
        target = validate_companion_path(raw_path, allow_nonexistent=True)
        target.mkdir(parents=True, exist_ok=True)
        return {"success": True, "path": str(target), "message": f"Folder ready: {target}"}

    def delete(self, raw_path: str) -> Dict[str, Any]:
        target = validate_companion_path(raw_path, allow_nonexistent=False)
        if not target.exists():
            raise FileNotFoundError(f"Path does not exist: {target}")
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return {"success": True, "path": str(target), "message": f"Deleted {target.name}."}


file_manager = FileManager()
