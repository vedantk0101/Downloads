"""Windows UI & Window Management using Win32 ctypes APIs."""

from __future__ import annotations

import ctypes
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from companion.config import companion_settings


class WindowController:
    def list_windows(self) -> List[Dict[str, Any]]:
        if os.name != "nt":
            return []
        user32 = ctypes.windll.user32
        windows: List[Dict[str, Any]] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum_cb(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.strip()
            if title:
                pid = ctypes.c_ulong(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                windows.append({"hwnd": int(hwnd), "title": title, "pid": int(pid.value)})
            return True

        user32.EnumWindows(enum_cb, 0)
        return windows

    def _find_hwnd(self, hwnd: Optional[int], title: Optional[str]) -> Optional[int]:
        if hwnd:
            return hwnd
        if not title:
            return None
        q = title.lower().strip()
        for w in self.list_windows():
            if q in w["title"].lower():
                return w["hwnd"]
        return None

    def perform(self, action: str, *, hwnd: Optional[int] = None, title: Optional[str] = None) -> Dict[str, Any]:
        act = action.lower().strip()
        if act == "list":
            wins = self.list_windows()
            return {"success": True, "windows": wins, "count": len(wins), "message": f"Found {len(wins)} open window(s)."}

        if act == "screenshot":
            return self.take_screenshot()

        if os.name != "nt":
            return {"success": False, "message": "Window control requires Windows."}

        target = self._find_hwnd(hwnd, title)
        if not target:
            return {"success": False, "message": f"Window not found: {title or hwnd}"}

        user32 = ctypes.windll.user32
        SW_RESTORE, SW_SHOWMINIMIZED, SW_SHOWMAXIMIZED = 9, 2, 3
        WM_CLOSE = 0x0010

        if act == "focus":
            user32.ShowWindow(target, SW_RESTORE)
            user32.SetForegroundWindow(target)
            return {"success": True, "hwnd": target, "message": "Window focused."}
        if act == "minimize":
            user32.ShowWindow(target, SW_SHOWMINIMIZED)
            return {"success": True, "hwnd": target, "message": "Window minimized."}
        if act == "maximize":
            user32.ShowWindow(target, SW_SHOWMAXIMIZED)
            return {"success": True, "hwnd": target, "message": "Window maximized."}
        if act == "restore":
            user32.ShowWindow(target, SW_RESTORE)
            return {"success": True, "hwnd": target, "message": "Window restored."}
        if act == "close":
            user32.PostMessageW(target, WM_CLOSE, 0, 0)
            return {"success": True, "hwnd": target, "message": "Window close requested."}

        return {"success": False, "message": f"Unsupported window action: {action}"}

    def take_screenshot(self) -> Dict[str, Any]:
        out_dir = companion_settings.storage_dir / "screenshots"
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_path = out_dir / f"sentinel_{stamp}.png"

        try:
            from PIL import ImageGrab  # type: ignore

            img = ImageGrab.grab()
            img.save(out_path, "PNG")
            return {"success": True, "path": str(out_path), "engine": "Pillow ImageGrab", "message": f"Screenshot saved to {out_path.name}."}
        except Exception:
            pass

        if os.name == "nt":
            ps_script = (
                "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
                "$b = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
                "$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
                "$g = [System.Drawing.Graphics]::FromImage($bmp); "
                "$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size); "
                f"$bmp.Save('{str(out_path).replace(chr(39), chr(39)*2)}', [System.Drawing.Imaging.ImageFormat]::Png); "
                "$g.Dispose(); $bmp.Dispose()"
            )
            proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps_script], capture_output=True, text=True, timeout=15, check=False)
            if proc.returncode == 0 and out_path.exists():
                return {"success": True, "path": str(out_path), "engine": "Windows System.Drawing", "message": f"Screenshot saved to {out_path.name}."}
            return {"success": False, "message": f"Screenshot failed: {proc.stderr or proc.stdout}"}

        return {"success": False, "message": "Screenshot capture requires Pillow or Windows."}


window_controller = WindowController()
