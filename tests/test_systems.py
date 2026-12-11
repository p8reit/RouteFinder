import unittest
from routefinder.systems import matching_names


class SystemAutocompleteTests(unittest.TestCase):
    def test_case_insensitive_ranked_substring(self):
        names = ["XC-N1", "C-N9", "C-N", "C-N2", "Jita"]
        self.assertEqual(matching_names(names, " c-n "),
                         ["C-N", "C-N2", "C-N9", "XC-N1"])

    def test_limit_and_empty_query(self):
        names = [f"SYS-{i:02}" for i in range(30)]
        self.assertEqual(matching_names(names, ""), names[:25])
        self.assertEqual(matching_names(names, "sys"), names[:25])

    def test_no_matches_and_duplicates(self):
        self.assertEqual(matching_names(["Jita"], "Amarr"), [])
        self.assertEqual(matching_names(["Jita", "Jita"], "jit"), ["Jita"])

    def test_search_uses_catalog(self):
        from unittest.mock import patch
        from routefinder.systems import search_systems
        with patch("routefinder.systems.system_catalog", return_value=("Jita", "Amarr", "C-N4OD")):
            self.assertEqual(search_systems("c-n"), ["C-N4OD"])
            self.assertEqual(search_systems("jita"), ["Jita"])
