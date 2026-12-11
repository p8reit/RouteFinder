import unittest
from unittest.mock import Mock
from routefinder.map_config import native_configs


class ManagedMapTests(unittest.TestCase):
    def test_requires_permission_and_link(self):
        user = object()
        maps = []
        for allowed, linked in [(True, True), (True, False), (False, True)]:
            m = Mock(wanderer_url="https://example.org", map_slug="home", map_api_key="test")
            m.accessible_by.return_value = allowed
            m.user_has_account.return_value = linked
            maps.append(m)
        self.assertEqual(native_configs(maps, user),
                         [{"base_url":"https://example.org","slug":"home","token":"test"}])

    def test_permission_failure_is_not_ignored(self):
        m = Mock()
        m.accessible_by.side_effect = RuntimeError("Unavailable")
        with self.assertRaises(RuntimeError):
            native_configs([m], object())
