import sys
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from routefinder.engine import Edge
from routefinder.home import changes, home_paths, monitor_home, snapshot, home_status

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
LATER = NOW + timedelta(hours=1)
SYSTEMS = {"Base": 1, "Trade": 2, "Entry": 3, "Home": 4, "Thera": 5, "Turnur": 6, "Side": 7}
NAMES = {value: name for name, value in SYSTEMS.items()}
HOLE = Edge(3, 4, "wanderer", "map", "xlarge", signature="ABC-123", usable_until=LATER)
SCOUT = Edge(5, 3, "scout", max_size="xlarge", signature="DEF-456", expires_at=LATER)
GATES = [Edge(1, 3), Edge(2, 1), Edge(6, 1)]


def routes(edges):
    return home_paths(edges, SYSTEMS, ("Base", "Trade"), "Home", "map", "xlarge", NOW)


def alert(edges, previous=None):
    return changes(routes(edges), NAMES, "Home", "xlarge", previous or {})


class HomeTests(unittest.TestCase):
    def test_managed_map_binding_and_snapshot(self):
        config = {"base_url": "https://example.org", "slug": "home", "origins": ["Base"]}
        record = Mock(wanderer_url="https://example.org/", map_slug="home", map_api_key="test")
        model = Mock()
        model.objects.get.return_value = record
        sde = Mock()
        sde.SolarSystem.objects.filter.return_value.values_list.side_effect = [
            SYSTEMS.items(), NAMES.items()]
        self.enterContext(patch.dict(sys.modules, {"eve_sde.models": sde}))
        self.enterContext(patch("routefinder.home.settings", ROUTEFINDER_HOME="Home"))
        self.enterContext(patch("routefinder.home.close_old_connections"))
        self.enterContext(patch("routefinder.home.apps.get_model", return_value=model))
        self.enterContext(patch("routefinder.home.load_gates", return_value=GATES))
        self.enterContext(patch("routefinder.home.load_signatures", return_value=[]))
        self.enterContext(patch("routefinder.home.datetime")).now.return_value = NOW
        resolve = self.enterContext(patch("routefinder.home.resolve_map_id", return_value="map"))
        self.enterContext(patch("routefinder.home.load_connections", return_value=([HOLE], {})))
        paths, names = snapshot(config)
        self.assertEqual(paths["Base"], [GATES[0], HOLE])
        self.assertEqual(names[4], "Home")
        record.map_slug = "other"
        with self.assertRaises(ValueError):
            snapshot(config)
        resolve.assert_called_once_with("https://example.org", "home", "test")

    def test_distances_and_stable_poll(self):
        edges = GATES + [HOLE]
        state, text = alert(edges)
        self.assertIn("Base 2 · Trade 3", text)
        self.assertIn("Base · 1G → Entry · `ABC-123` → Home", text)
        self.assertIsNone(alert(reversed(edges), state)[1])
        self.assertIsNone(alert(GATES + [replace(HOLE, usable_until=LATER + timedelta(hours=1))], state)[1])

    def test_scout_routes_and_gate_only_turnur(self):
        state, _ = alert(GATES + [HOLE])
        self.assertNotIn("Turnur", state)
        for hub in ("Thera", "Turnur"):
            edges = GATES + [HOLE, replace(SCOUT, origin=SYSTEMS[hub])]
            new, text = alert(edges, state)
            self.assertIn(hub + " · `DEF-456` → Entry", text)
            self.assertEqual(new["Base"], state["Base"])
            self.assertIn("Scout exit lost", alert(GATES + [HOLE], new)[1])

    def test_alternate_chain_and_rescan(self):
        state, _ = alert(GATES + [HOLE])
        side = replace(HOLE, origin=7, destination=3, signature=None)
        updated, text = alert(GATES + [HOLE, side], state)
        self.assertIsNone(text)
        self.assertIsNone(alert(GATES + [HOLE, replace(side, signature="GHJ-123")], updated)[1])
        self.assertIsNone(alert(GATES + [HOLE], state | {7: "legacy"})[1])
        self.assertIsNone(alert(GATES + [HOLE, replace(side, destination=2)], state)[1])

    def test_update_keeps_complete_context(self):
        state, _ = alert(GATES + [HOLE])
        _, text = alert(GATES + [replace(HOLE, signature="NEW-123")], state)
        self.assertIn("Jumps · Base 2 · Trade 3", text)
        self.assertIn("Scout · Thera — · Turnur —", text)
        self.assertIn("Base route updated", text)
        self.assertIn("NEW-123", text)
        self.assertIn("Check mass and life", text)

    def test_no_path_and_reopening(self):
        state, _ = alert(GATES + [HOLE])
        for hole in (replace(HOLE, map_id="wrong"), replace(HOLE, max_size="small"),
                     replace(HOLE, usable_until=NOW)):
            empty, message = alert(GATES + [hole], state)
            self.assertIn("No route", message)
            self.assertIsNone(alert(GATES + [hole], empty)[1])
            self.assertIn("ABC-123", alert(GATES + [HOLE], empty)[1])


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.channel = Mock(id=45, guild=Mock(id=123), send=AsyncMock())
        self.bot = Mock()
        self.bot.get_channel.return_value = self.channel
        config = SimpleNamespace(DISCORD_GUILD_ID="123", ROUTEFINDER_HOME="Home",
                                 ROUTEFINDER_HOME_ALERTS={"channel_id": 45})
        self.enterContext(patch("routefinder.home.settings", config))
        self.cache = self.enterContext(patch("routefinder.home.cache", new_callable=AsyncMock))
        self.cache.aadd.return_value = True
        self.cache.aget.return_value = {}
        self.snapshot = self.enterContext(patch("routefinder.home.snapshot",
                                               return_value=(routes(GATES + [HOLE]), NAMES)))

    async def test_delivery_and_deduplication(self):
        await monitor_home(self.bot)
        self.bot.get_channel.assert_called_once_with(45)
        self.cache.aget.return_value = self.cache.aset.await_args.args[1]
        await monitor_home(self.bot)
        self.channel.send.assert_awaited_once()
        self.assertEqual(self.channel.send.await_args.kwargs["allowed_mentions"].to_dict()["parse"], [])

    async def test_wrong_server(self):
        self.channel.guild.id = 124
        with self.assertRaises(ValueError):
            await monitor_home(self.bot)
        self.snapshot.assert_not_called()
        self.channel.send.assert_not_awaited()

    async def test_outages_do_not_advance_cache(self):
        self.snapshot.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            await monitor_home(self.bot)
        self.channel.send.assert_not_awaited()
        self.snapshot.side_effect = None
        self.channel.send.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            await monitor_home(self.bot)
        self.cache.aset.assert_not_awaited()


    def status_context(self, allowed=True):
        self.channel.permissions_for.return_value.view_channel = allowed
        ctx = Mock(guild_id=123, author=Mock())
        ctx.followup.send = AsyncMock()
        return ctx

    async def test_status_preview_and_publish_without_cache(self):
        ctx = self.status_context()
        self.assertIn("previewed", await home_status(self.bot, ctx))
        ctx.followup.send.assert_awaited_once()
        self.assertTrue(ctx.followup.send.await_args.kwargs["ephemeral"])
        self.channel.send.assert_not_awaited()
        self.assertIn("published", await home_status(self.bot, ctx, publish=True))
        self.channel.send.assert_awaited_once()
        self.assertIn("Manual status", self.channel.send.await_args.kwargs["embed"].footer.text)
        self.cache.aadd.assert_not_called()
        self.cache.aget.assert_not_called()
        self.cache.aset.assert_not_called()

    async def test_status_denial_and_no_route(self):
        ctx = self.status_context(False)
        self.assertIn("do not have access", await home_status(self.bot, ctx, publish=True))
        self.snapshot.assert_not_called()
        self.channel.send.assert_not_awaited()
        ctx = self.status_context()
        self.snapshot.return_value = (routes(GATES), NAMES)
        await home_status(self.bot, ctx)
        self.assertIn("No route", ctx.followup.send.await_args.kwargs["embed"].title)

    async def test_status_full_route(self):
        ctx = self.status_context()
        await home_status(self.bot, ctx, full_route=True)
        self.assertGreaterEqual(ctx.followup.send.await_count, 2)
        detail = ctx.followup.send.await_args.kwargs["embed"].description
        self.assertIn("ABC-123", detail)
        self.assertIn("Trade", detail)
