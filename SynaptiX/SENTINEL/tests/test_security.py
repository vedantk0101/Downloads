"""Security tests: path traversal, URL validation, command injection, secret redaction, permissions, emergency stop."""

from __future__ import annotations

import os
import unittest

from backend.schemas.actions import ActionType, PermissionCategory
from backend.security.audit import emergency_stop
from backend.security.auth import redact_secrets
from backend.security.permissions import permission_manager
from backend.security.validator import (
    SecurityValidationError,
    detect_shell_injection,
    validate_dev_command,
    validate_file_path,
    validate_url,
)


class TestSecurityValidator(unittest.TestCase):
    def test_blocks_relative_path_traversal(self):
        with self.assertRaises(SecurityValidationError):
            validate_file_path("../../Windows/System32/config/SAM", allow_nonexistent=True)

    def test_blocks_null_byte_in_path(self):
        with self.assertRaises(SecurityValidationError):
            validate_file_path("C:\\temp\\bad\x00file.txt", allow_nonexistent=True)

    def test_blocks_protected_system_path(self):
        with self.assertRaises(SecurityValidationError):
            validate_file_path("C:\\Windows\\System32\\config\\SYSTEM", allow_nonexistent=True)

    def test_blocks_write_to_program_files(self):
        with self.assertRaises(SecurityValidationError):
            validate_file_path("C:\\Program Files\\TestApp\\evil.exe", allow_nonexistent=True, write_operation=True)

    def test_url_validation_allows_http_https(self):
        self.assertEqual(validate_url("github.com"), "https://github.com")
        self.assertEqual(validate_url("https://example.com/path"), "https://example.com/path")

    def test_url_validation_blocks_dangerous_schemes(self):
        for bad in ("javascript:alert(1)", "file:///C:/Windows/win.ini", "data:text/html,<script>x</script>"):
            with self.assertRaises(SecurityValidationError):
                validate_url(bad)

    def test_detects_shell_injection(self):
        self.assertTrue(detect_shell_injection("foo && rm -rf /"))
        self.assertTrue(detect_shell_injection("test; calc.exe"))
        self.assertTrue(detect_shell_injection("powershell -enc ABCDEF"))
        self.assertFalse(detect_shell_injection("pytest-verbose"))

    def test_dev_command_allowlist_blocks_arbitrary(self):
        with self.assertRaises(SecurityValidationError):
            validate_dev_command("arbitrary_shell_exec")
        with self.assertRaises(SecurityValidationError):
            validate_dev_command("pytest", ["--foo;whoami"])
        cmd, requires_confirm, _ = validate_dev_command("npm_install")
        self.assertTrue(requires_confirm)
        self.assertEqual(cmd[0], "npm")

    def test_secret_redaction(self):
        sample = "Authorization: Bearer abcdefghijklmnopqrstuvwxyz123456 and key sk-1234567890abcdef123456"
        redacted = redact_secrets(sample)
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz123456", redacted)
        self.assertNotIn("sk-1234567890abcdef123456", redacted)
        self.assertIn("REDACTED", redacted)

    def test_permissions_and_confirmation_required(self):
        orig = permission_manager.get_permission(PermissionCategory.FILE_ACCESS)
        try:
            permission_manager.update_permission(PermissionCategory.FILE_ACCESS, granted=False)
            allowed, reason = permission_manager.check_action(ActionType.SEARCH_FILES)
            self.assertFalse(allowed)
            self.assertIn("disabled", reason.lower())
        finally:
            permission_manager.update_permission(
                PermissionCategory.FILE_ACCESS,
                granted=orig["granted"],
                scope=orig["scope"],
                ask_for_sensitive=orig["ask_for_sensitive"],
            )
        self.assertTrue(permission_manager.requires_confirmation(ActionType.FILE_DELETE))
        self.assertTrue(permission_manager.requires_confirmation(ActionType.KILL_PROCESS))

    def test_emergency_stop_lifecycle(self):
        state = emergency_stop.trigger("unit test")
        self.assertTrue(state["stopped"])
        self.assertTrue(emergency_stop.is_stopped)
        state = emergency_stop.reset()
        self.assertFalse(state["stopped"])
        self.assertFalse(emergency_stop.is_stopped)


if __name__ == "__main__":
    unittest.main()
