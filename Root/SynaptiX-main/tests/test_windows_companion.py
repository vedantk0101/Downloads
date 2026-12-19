"""Tests for Windows Companion modules: app discovery, settings nav, file manager, real system monitor."""

from __future__ import annotations

import os
import shutil
import unittest
from pathlib import Path

from companion.windows.app_discovery import app_discovery
from companion.windows.file_manager import file_manager
from companion.windows.settings_nav import settings_navigator
from companion.windows.system_monitor import system_monitor


class TestWindowsCompanion(unittest.TestCase):
    def test_settings_catalog_resolution(self):
        expected_cases = [
            ("bluetooth", "ms-settings:bluetooth"),
            ("sign-in options", "ms-settings:signinoptions"),
            ("Open Accounts in Settings", "ms-settings:yourinfo"),
            ("display settings", "ms-settings:display"),
            ("windows update", "ms-settings:windowsupdate"),
            ("wi-fi", "ms-settings:network-wifi"),
        ]
        for query, uri in expected_cases:
            resolved = settings_navigator.resolve(query)
            self.assertIsNotNone(resolved, f"Failed to resolve '{query}'")
            self.assertEqual(resolved["uri"], uri)

        categories = {item["category"] for item in settings_navigator.catalog()}
        self.assertGreaterEqual(len(categories), 11)

    def test_real_system_monitor_metrics(self):
        summary = system_monitor.summary()
        self.assertIn("timestamp", summary)
        self.assertIn("cpu", summary)
        self.assertIn("memory", summary)
        if os.name == "nt":
            self.assertTrue(summary["memory"]["supported"])
            self.assertGreater(summary["memory"]["total_gb"], 0)
            self.assertGreaterEqual(summary["memory"]["usage_percent"], 0)
            self.assertGreater(len(summary["storage"]), 0)
            procs = system_monitor.processes(limit=10)
            self.assertGreater(len(procs["processes"]), 0)

    def test_app_discovery_returns_indexed_apps(self):
        res = app_discovery.list_apps(refresh=True, limit=25)
        self.assertIn("apps", res)
        if os.name == "nt":
            self.assertGreater(res["count"], 0)

    def test_file_manager_crud_and_search(self):
        root = Path(__file__).resolve().parent.parent / "storage" / "_test_fm"
        shutil.rmtree(root, ignore_errors=True)
        try:
            file_manager.mkdir(str(root / "sub"))
            f1 = root / "presentation_120.pptx"
            f1.write_text("demo", encoding="utf-8")

            srch = file_manager.search("120", roots=[str(root)])
            self.assertEqual(srch["count"], 1)
            self.assertEqual(srch["results"][0]["name"], "presentation_120.pptx")

            copied = file_manager.copy(str(f1), str(root / "sub"))
            self.assertTrue(Path(copied["destination"]).exists())

            renamed = file_manager.rename(copied["destination"], "renamed_120.pptx")
            self.assertTrue(Path(renamed["new_path"]).exists())

            moved = file_manager.move(renamed["new_path"], str(root))
            self.assertTrue(Path(moved["destination"]).exists())

            deleted = file_manager.delete(moved["destination"])
            self.assertTrue(deleted["success"])
            self.assertFalse(Path(moved["destination"]).exists())
        finally:
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
