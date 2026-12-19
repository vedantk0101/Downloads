"""Universal Windows Settings navigation using official ms-settings: URIs."""

from __future__ import annotations

import difflib
import os
import re
import subprocess
from typing import Any, Dict, List, Optional

SETTINGS_CATALOG: List[Dict[str, Any]] = [
    # System
    {"category": "System", "name": "System", "uri": "ms-settings:system", "aliases": ["system", "system settings"]},
    {"category": "System", "name": "Display", "uri": "ms-settings:display", "aliases": ["display", "screen", "resolution", "brightness", "monitor"]},
    {"category": "System", "name": "Sound", "uri": "ms-settings:sound", "aliases": ["sound", "audio", "volume", "speakers", "microphone output"]},
    {"category": "System", "name": "Notifications", "uri": "ms-settings:notifications", "aliases": ["notifications", "alerts", "banners"]},
    {"category": "System", "name": "Focus", "uri": "ms-settings:quiethours", "aliases": ["focus", "focus assist", "do not disturb"]},
    {"category": "System", "name": "Power & battery", "uri": "ms-settings:powersleep", "aliases": ["power", "sleep", "battery", "power and battery", "energy"]},
    {"category": "System", "name": "Storage", "uri": "ms-settings:storagesense", "aliases": ["storage", "disk", "disk space", "storage sense"]},
    {"category": "System", "name": "Multitasking", "uri": "ms-settings:multitasking", "aliases": ["multitasking", "snap", "virtual desktops"]},
    {"category": "System", "name": "About", "uri": "ms-settings:about", "aliases": ["about", "pc specs", "device specifications", "system info"]},
    {"category": "System", "name": "Remote Desktop", "uri": "ms-settings:remotedesktop", "aliases": ["remote desktop", "rdp"]},
    {"category": "System", "name": "Clipboard", "uri": "ms-settings:clipboard", "aliases": ["clipboard", "copy history"]},
    {"category": "System", "name": "Optional features", "uri": "ms-settings:optionalfeatures", "aliases": ["optional features", "windows features"]},
    # Bluetooth & devices
    {"category": "Bluetooth & devices", "name": "Bluetooth & devices", "uri": "ms-settings:bluetooth", "aliases": ["bluetooth", "bluetooth devices", "paired devices", "turn on bluetooth"]},
    {"category": "Bluetooth & devices", "name": "Printers & scanners", "uri": "ms-settings:printers", "aliases": ["printers", "scanners", "print"]},
    {"category": "Bluetooth & devices", "name": "Mouse", "uri": "ms-settings:mousetouchpad", "aliases": ["mouse", "pointer", "cursor"]},
    {"category": "Bluetooth & devices", "name": "Keyboard", "uri": "ms-settings:keyboard", "aliases": ["keyboard", "typing hardware"]},
    {"category": "Bluetooth & devices", "name": "Touchpad", "uri": "ms-settings:devices-touchpad", "aliases": ["touchpad", "trackpad"]},
    {"category": "Bluetooth & devices", "name": "USB", "uri": "ms-settings:usb", "aliases": ["usb", "usb devices"]},
    {"category": "Bluetooth & devices", "name": "Connected Devices", "uri": "ms-settings:connecteddevices", "aliases": ["devices", "connected devices"]},
    # Network & Internet
    {"category": "Network & Internet", "name": "Network & Internet", "uri": "ms-settings:network-status", "aliases": ["network", "internet", "network status"]},
    {"category": "Network & Internet", "name": "Wi-Fi", "uri": "ms-settings:network-wifi", "aliases": ["wifi", "wi-fi", "wireless"]},
    {"category": "Network & Internet", "name": "Ethernet", "uri": "ms-settings:network-ethernet", "aliases": ["ethernet", "lan", "wired network"]},
    {"category": "Network & Internet", "name": "VPN", "uri": "ms-settings:network-vpn", "aliases": ["vpn"]},
    {"category": "Network & Internet", "name": "Proxy", "uri": "ms-settings:network-proxy", "aliases": ["proxy"]},
    {"category": "Network & Internet", "name": "Mobile hotspot", "uri": "ms-settings:network-mobilehotspot", "aliases": ["hotspot", "mobile hotspot"]},
    {"category": "Network & Internet", "name": "Advanced network settings", "uri": "ms-settings:network-advancedsettings", "aliases": ["advanced network", "network adapters"]},
    # Personalization
    {"category": "Personalization", "name": "Personalization", "uri": "ms-settings:personalization", "aliases": ["personalization", "appearance"]},
    {"category": "Personalization", "name": "Background", "uri": "ms-settings:personalization-background", "aliases": ["background", "wallpaper"]},
    {"category": "Personalization", "name": "Colors", "uri": "ms-settings:colors", "aliases": ["colors", "accent color", "dark mode", "light mode"]},
    {"category": "Personalization", "name": "Themes", "uri": "ms-settings:themes", "aliases": ["themes", "theme"]},
    {"category": "Personalization", "name": "Lock screen", "uri": "ms-settings:lockscreen", "aliases": ["lock screen"]},
    {"category": "Personalization", "name": "Start", "uri": "ms-settings:personalization-start", "aliases": ["start menu", "start settings"]},
    {"category": "Personalization", "name": "Taskbar", "uri": "ms-settings:taskbar", "aliases": ["taskbar"]},
    {"category": "Personalization", "name": "Fonts", "uri": "ms-settings:fonts", "aliases": ["fonts", "font"]},
    # Apps
    {"category": "Apps", "name": "Installed apps", "uri": "ms-settings:appsfeatures", "aliases": ["apps", "installed apps", "programs", "uninstall"]},
    {"category": "Apps", "name": "Default apps", "uri": "ms-settings:defaultapps", "aliases": ["default apps", "file associations"]},
    {"category": "Apps", "name": "Startup apps", "uri": "ms-settings:startupapps", "aliases": ["startup", "startup apps", "boot apps"]},
    # Accounts
    {"category": "Accounts", "name": "Your info", "uri": "ms-settings:yourinfo", "aliases": ["accounts", "account", "account settings", "your info", "profile", "my account"]},
    {"category": "Accounts", "name": "Sign-in options", "uri": "ms-settings:signinoptions", "aliases": ["sign-in options", "sign in", "password", "pin", "windows hello", "fingerprint"]},
    {"category": "Accounts", "name": "Email & accounts", "uri": "ms-settings:emailandaccounts", "aliases": ["email and accounts", "email accounts"]},
    {"category": "Accounts", "name": "Other users", "uri": "ms-settings:otherusers", "aliases": ["other users", "family", "users"]},
    {"category": "Accounts", "name": "Windows backup", "uri": "ms-settings:backup", "aliases": ["windows backup", "backup", "sync"]},
    # Time & Language
    {"category": "Time & Language", "name": "Date & time", "uri": "ms-settings:dateandtime", "aliases": ["date and time", "time", "clock settings", "timezone"]},
    {"category": "Time & Language", "name": "Language & region", "uri": "ms-settings:regionlanguage", "aliases": ["language", "region", "language and region"]},
    {"category": "Time & Language", "name": "Typing", "uri": "ms-settings:typing", "aliases": ["typing", "autocorrect", "spellcheck"]},
    # Gaming
    {"category": "Gaming", "name": "Xbox Game Bar", "uri": "ms-settings:gaming-gamebar", "aliases": ["game bar", "xbox game bar", "gaming"]},
    {"category": "Gaming", "name": "Captures", "uri": "ms-settings:gaming-gamedvr", "aliases": ["captures", "screen recording"]},
    {"category": "Gaming", "name": "Game Mode", "uri": "ms-settings:gaming-gamemode", "aliases": ["game mode"]},
    # Accessibility
    {"category": "Accessibility", "name": "Accessibility", "uri": "ms-settings:easeofaccess-display", "aliases": ["accessibility", "ease of access", "text size"]},
    {"category": "Accessibility", "name": "Narrator", "uri": "ms-settings:easeofaccess-narrator", "aliases": ["narrator", "screen reader"]},
    {"category": "Accessibility", "name": "Magnifier", "uri": "ms-settings:easeofaccess-magnifier", "aliases": ["magnifier", "zoom"]},
    {"category": "Accessibility", "name": "Accessibility Keyboard", "uri": "ms-settings:easeofaccess-keyboard", "aliases": ["sticky keys", "on-screen keyboard"]},
    {"category": "Accessibility", "name": "Accessibility Mouse", "uri": "ms-settings:easeofaccess-mouse", "aliases": ["mouse keys"]},
    # Privacy & Security
    {"category": "Privacy & Security", "name": "Windows Security", "uri": "ms-settings:windowsdefender", "aliases": ["windows security", "defender", "antivirus", "security", "firewall"]},
    {"category": "Privacy & Security", "name": "Location", "uri": "ms-settings:privacy-location", "aliases": ["location", "location privacy"]},
    {"category": "Privacy & Security", "name": "Camera", "uri": "ms-settings:privacy-webcam", "aliases": ["camera", "webcam", "camera permissions"]},
    {"category": "Privacy & Security", "name": "Microphone", "uri": "ms-settings:privacy-microphone", "aliases": ["microphone", "mic privacy", "microphone permissions"]},
    {"category": "Privacy & Security", "name": "Diagnostics & feedback", "uri": "ms-settings:privacy-feedback", "aliases": ["diagnostics", "telemetry", "feedback"]},
    {"category": "Privacy & Security", "name": "App permissions", "uri": "ms-settings:privacy", "aliases": ["privacy", "app permissions", "privacy settings"]},
    # Windows Update
    {"category": "Windows Update", "name": "Windows Update", "uri": "ms-settings:windowsupdate", "aliases": ["windows update", "update", "check for updates"]},
    {"category": "Windows Update", "name": "Update history", "uri": "ms-settings:windowsupdate-history", "aliases": ["update history"]},
    {"category": "Windows Update", "name": "Advanced options", "uri": "ms-settings:windowsupdate-options", "aliases": ["update advanced options"]},
]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


class SettingsNavigator:
    def catalog(self) -> List[Dict[str, Any]]:
        return SETTINGS_CATALOG

    def resolve(self, destination: str) -> Optional[Dict[str, Any]]:
        q = _norm(destination)
        if not q:
            return None
        if destination.strip().lower().startswith("ms-settings:"):
            target_uri = destination.strip().lower()
            for item in SETTINGS_CATALOG:
                if item["uri"] == target_uri:
                    return item
            return None

        best_score = 0.0
        best_item: Optional[Dict[str, Any]] = None
        for item in SETTINGS_CATALOG:
            keys = [item["name"], item["category"]] + item["aliases"]
            for k in keys:
                kn = _norm(k)
                if q == kn:
                    score = 100.0
                elif q in kn:
                    score = 86.0
                elif kn in q:
                    score = 80.0
                else:
                    ratio = difflib.SequenceMatcher(None, q, kn).ratio()
                    score = ratio * 75.0 if ratio >= 0.58 else 0.0
                if score > best_score:
                    best_score = score
                    best_item = item
        return best_item if best_score >= 45.0 else None

    def open(self, destination: str) -> Dict[str, Any]:
        entry = self.resolve(destination)
        if not entry:
            return {
                "success": False,
                "message": f"Could not match '{destination}' to a supported Windows Settings destination.",
            }

        uri = entry["uri"]
        if os.name == "nt":
            try:
                os.startfile(uri)  # type: ignore[attr-defined]
            except OSError:
                try:
                    subprocess.Popen(["explorer.exe", uri], shell=False)
                except OSError as exc:
                    return {"success": False, "message": f"Failed to open Windows Settings ({uri}): {exc}"}
        else:
            return {
                "success": False,
                "uri": uri,
                "message": "Windows Settings navigation requires Windows.",
            }

        note = ""
        if "bluetooth" in destination.lower() and ("turn on" in destination.lower() or "enable" in destination.lower()):
            note = " Windows restricts changing Bluetooth state directly without system policy privileges; the Bluetooth settings page was opened instead."
        return {
            "success": True,
            "category": entry["category"],
            "name": entry["name"],
            "uri": uri,
            "message": f"Opened Windows Settings: {entry['category']} → {entry['name']}.{note}",
        }


settings_navigator = SettingsNavigator()
