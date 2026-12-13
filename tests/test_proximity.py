import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from routefinder import proximity


def system(name, x=0):
    return SimpleNamespace(name=name, x=x, y=0, z=0, is_wh_space=False, is_triglavian_space=False)


def hole(sig_id="10", hub="Thera"):
    return SimpleNamespace(id=sig_id, hub_id=3, hub_signature="HUB-123", system_id=2,
                           hub_name=hub, signature="EXT-123", max_ship_size="large",
                           expires_at=datetime(2030, 1, 1, tzinfo=timezone.utc))


class RangeTests(unittest.TestCase):
    def setUp(self):
        self.systems = {1: system("Base"), 2: system("Entrance", proximity.METERS_PER_LY * 5)}
        self.pinger = {"system_id": 1, "min_ping_distance_jump": 19}

    def messages(self, **overrides):
        return proximity.candidate_messages(self.pinger | overrides, [hole()], self.systems, {2: 19})

    def test_jump_distance_ly_and_mentions(self):
        self.assertIn("19j from Base", self.messages()["10"][0])
        self.assertFalse(self.messages(min_ping_distance_jump=7))
        self.assertTrue(self.messages(min_ping_distance_jump=7, min_ping_distance_ly=5))
        self.assertFalse(self.messages(ping_for_thera=False, always_ping=True))
        opts = {"ping_here_under_distance_jump": 19, "ping_everyone_under_distance_ly": 5}
        self.assertTrue(self.messages(**opts)["10"][0].startswith("@everyone "))
        self.assertTrue(self.messages(ping_type="@everyone", ping_here_under_distance_jump=19)["10"][0]
                        .startswith("@here "))

    def test_space_filters_and_unreachable(self):
        watch = self.pinger | {"always_ping": True}
        self.assertIn("no gate route", proximity.candidate_messages(
            watch, [hole()], self.systems, {})["10"][0])
        for attr in ("is_triglavian_space", "is_wh_space"):
            setattr(self.systems[2], attr, True)
            self.assertFalse(proximity.candidate_messages(watch, [hole()], self.systems, {}))
            setattr(self.systems[2], attr, False)


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.state = {}
        self.channel = Mock(id=5, send=AsyncMock())
        self.cache = self.enterContext(patch("routefinder.proximity.cache", new_callable=AsyncMock))
        self.cache.aget.side_effect = self.state.get
        self.cache.aset.side_effect = lambda k, v, timeout: self.state.update({k: v})
        self.old = {"old": ("old msg", False)}
        self.new = {"new": ("@here new", True)}

    async def deliver(self, candidates, preview=False):
        await proximity._deliver(self.channel, "key", candidates, preview)

    async def test_baseline_dedup_delivery_failure_and_reopening(self):
        await self.deliver(self.old)
        self.channel.send.assert_not_awaited()
        self.channel.send.side_effect = OSError
        with self.assertRaises(OSError):
            await self.deliver(self.old | self.new)
        self.assertEqual(self.state["key"], ["old"])
        self.channel.send.side_effect = None
        await self.deliver(self.old | self.new)
        await self.deliver(self.old | self.new)
        await self.deliver(self.old)
        await self.deliver(self.new)
        self.assertEqual(self.channel.send.await_count, 3)
        self.assertEqual(self.channel.send.await_args.kwargs["allowed_mentions"].to_dict()["parse"],
                         ["everyone"])

    async def test_preview_never_posts_and_has_own_baseline(self):
        self.assertNotEqual(proximity._watch_key(1, "preview", {}), proximity._watch_key(1, "live", {}))
        await self.deliver(self.old, True)
        with self.assertLogs(proximity.logger.name, level="INFO") as log:
            await self.deliver(self.old | self.new, True)
        self.assertIn("@here new", log.output[0])
        self.channel.send.assert_not_awaited()
