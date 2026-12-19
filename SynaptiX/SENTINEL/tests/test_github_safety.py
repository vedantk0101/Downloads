import unittest
from backend.schemas.actions import ActionType
from backend.security.permissions import permission_manager
from companion.services.github_service import delete_repository, create_blank_repository

class TestGitHubSafety(unittest.TestCase):
    def test_repository_deletion_requires_confirmation(self):
        self.assertTrue(permission_manager.requires_confirmation(ActionType.GITHUB_DELETE_REPO))

    def test_create_requires_valid_visibility(self):
        with self.assertRaises(ValueError):
            create_blank_repository("demo", "world")

    def test_delete_requires_owner_repo_slug(self):
        with self.assertRaises(ValueError):
            delete_repository("https://github.com/owner/repo")
