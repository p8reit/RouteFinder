from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from routefinder.engine import Edge, ZARZAKH
from routefinder.evescout import ScoutHole
from routefinder.scout_catalog import gate_distances, render_holes

NOW = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
HOLE = ScoutHole(hub_name="Thera", hub_id=10, hub_signature="HUB-001", system_name="Entry",
                 system_id=20, signature="ENT-001", max_ship_size="xlarge",
                 expires_at=NOW + timedelta(days=1, hours=2))


class CatalogTests(unittest.TestCase):
    def test_seven_jump_zarzakh_shortcut_and_nineteen_gate_route(self):
        # Synthetic directed routes with the distances observed in production.
        direct = [1, 101, 102, ZARZAKH, 104, 105, 106, 20]
        safe = list(range(1, 21))
        edges = [Edge(a, b) for route in (direct, safe) for a, b in zip(route, route[1:])]
        edges += [Edge(1, 20, "scout"), Edge(1, 20, "bridge")]
        self.assertEqual(gate_distances(edges, 1)[20], 19)
        self.assertNotIn(1, gate_distances(edges, 20))
        self.assertNotIn(ZARZAKH, gate_distances(edges, 1))
        self.assertEqual(gate_distances(edges, ZARZAKH), {})

    def test_sorted_entrances_and_known_unreachable(self):
        other = replace(HOLE, hub_name="Turnur", system_name="Before", system_id=21)
        unreachable = replace(HOLE, system_name="Unavailable", system_id=22)
        text = render_holes([other, unreachable, HOLE], now=NOW, origin="Entry", distances={20:0,21:1})
        self.assertIn("0 gates · Entry `ENT-001` → Thera `HUB-001` · XL · expires 02 Dec 14:00 EVE", text)
        self.assertIn("1 gate · Before", text.splitlines()[2])
        self.assertIn("No gate route · Unavailable", text.splitlines()[3])

    def test_grouping_hub_filter_expiry_and_pages(self):
        turnur = replace(HOLE, hub_name="Turnur", system_name="A")
        expired = replace(HOLE, expires_at=NOW, system_name="Expired")
        holes = [turnur, expired] + [replace(HOLE, system_name=f"B{i:02d}") for i in range(12)]
        first = render_holes(holes, now=NOW)
        second = render_holes(holes, now=NOW, page=2)
        self.assertIn("13 active", first)
        self.assertEqual(len(first.splitlines()), 11)
        self.assertIn("B09", first)
        self.assertIn("Turnur", second.splitlines()[-1])
        self.assertNotIn("Expired", first + second)
        self.assertNotIn("Thera", render_holes(holes, now=NOW, hub="Turnur"))
        self.assertIn("1 to 2", render_holes(holes, now=NOW, page=3))
        self.assertIn("No active", render_holes([expired], now=NOW))


class CatalogCommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_private_access_and_response(self):
        # Existing isolated settings fixture is imported by the standalone command tests.
        from test_access import RouteFinderCog
        ctx = Mock(author=SimpleNamespace(id=5), defer=AsyncMock(), followup=Mock(send=AsyncMock()))
        with patch("routefinder.cogs.routes.check_access", new_callable=AsyncMock) as access, \
                patch("routefinder.cogs.routes.list_holes", return_value="rows") as listing:
            access.side_effect = [False, True]
            await RouteFinderCog.holes.callback(None, ctx, "A", "Thera", 2)
            listing.assert_not_called()
            await RouteFinderCog.holes.callback(None, ctx, "A", "Thera", 2)
            access.assert_awaited_with(ctx, ctx.author, "holes")
            listing.assert_called_once_with("A", "Thera", 2)
            self.assertTrue(ctx.followup.send.await_args.kwargs["ephemeral"])
