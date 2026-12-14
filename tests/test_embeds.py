import unittest
from datetime import datetime, timezone

from routefinder.embeds import home_embed, reply_embeds, scout_embed, scout_multi_embed


class EmbedTests(unittest.TestCase):
    def test_scout_fields(self):
        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        data = scout_embed("Thera", "9D6O-M", "C-N4OD", "xlarge",
                           "ABC-123", 11, 7, now).to_dict()
        self.assertEqual(data["title"], "New signature from Thera detected in 9D6O-M")
        fields = {field["name"]: field["value"] for field in data["fields"]}
        self.assertIn("7 jumps", fields["Distance from C-N4OD"])
        self.assertIn("11 jumps", fields["Distance from C-N4OD"])
        self.assertEqual(fields["Wormhole size"], "Extra-Large")
        self.assertEqual(fields["Hub signature"], "ABC-123")
        self.assertIn("timestamp", data)

    def test_home_fields_and_details(self):
        data = home_embed("**Brothel · Home** · xlarge\n"
                          "Jumps · Base 2 · Trade 3\n"
                          "Scout · Thera 4 · Turnur —\n"
                          "Base route updated\n"
                          "Base · Ansiblex → Entry\n"
                          "Scout first · Check mass and life",
                          now=datetime.now(timezone.utc)).to_dict()
        self.assertEqual(data["title"], "Brothel · Home · xlarge")
        self.assertIn("Base route updated", data["description"])
        self.assertIn("Ansiblex", data["description"])
        self.assertEqual(data["fields"][0]["value"], "Base 2 · Trade 3")
        self.assertEqual(data["fields"][1]["value"], "Thera 4 · Turnur —")

    def test_reply_chunks_preserve_all_text(self):
        text = "a" * 5000 + "\n" + "route\n" * 1000
        embeds = list(reply_embeds(text))
        self.assertEqual("".join(e.description for e in embeds), text)
        self.assertTrue(all(len(e.description) <= 3900 for e in embeds))


    def test_multi_origin_embed(self):
        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        data = scout_multi_embed("Thera", "9D6O-M", "xlarge", "ABC-123",
                                [("C-N4OD", 11, 7), ("Alsavoinon", 18, 12)], now).to_dict()
        fields = {f["name"]: f["value"] for f in data["fields"]}
        self.assertIn("7 jumps", fields["Distance from C-N4OD"])
        self.assertIn("12 jumps", fields["Distance from Alsavoinon"])
        self.assertEqual(len(fields), 4)
