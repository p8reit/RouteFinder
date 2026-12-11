import unittest
from routefinder.service import permitted_maps

class AccessTests(unittest.TestCase):
    def test_explicit_groups_only(self):
        a = {"group_ids": [1]}
        b = {"group_ids": [2]}
        c = {"group_ids": []}
        self.assertEqual(permitted_maps([a,b,c], {1}), [a])
        self.assertEqual(permitted_maps([a,b,c], set()), [])
