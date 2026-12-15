"""Standalone integration tests with an isolated Django database and fake AuthBot identity."""
import asyncio
import sys
import unittest
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import discord
import django
from django.conf import settings

if not settings.configured:
    settings.configure(
        INSTALLED_APPS=["routefinder"], DISCORD_GUILD_ID="123",
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        ROUTEFINDER_COMMAND_GROUP="Fleet Command",
    )
    django.setup()

from django.core.management import call_command
from django.db import connection
from django.test import override_settings
from routefinder.access import authorize, DENIED
from routefinder.models import DailyUsage, RouteRole
from routefinder.cogs.routes import RouteFinderCog, StagingView, check_access


def setUpModule():
    if connection.settings_dict["NAME"] != ":memory:":
        raise RuntimeError("Run standalone against an isolated in-memory database")
    call_command("migrate", verbosity=0)


class AccessTests(unittest.TestCase):
    def setUp(self):
        DailyUsage.objects.all().delete()
        RouteRole.objects.all().delete()
        self.user = Mock(is_active=True)
        self.user.has_perm.return_value = True
        self.command(True)
        self.auth = SimpleNamespace(get_auth_user=Mock(return_value=self.user),
                                    NotAuthenticated=LookupError)
        modules = patch.dict(sys.modules, {"aadiscordbot.utils.auth": self.auth,
                                           "aadiscordbot.cogs.utils.exceptions": self.auth})
        modules.start()
        self.addCleanup(modules.stop)

    def command(self, enabled):
        self.user.groups.filter.return_value.exists.return_value = enabled

    def test_role_lifecycle_and_admin_isolation(self):
        for _ in range(2):
            authorize(123, 1, [], "grant", role_id=99)
        self.assertEqual(RouteRole.objects.count(), 1)
        self.assertIn("<@&99>", authorize(123, 1, [], "list"))
        self.user.groups.filter.assert_called_with(name="Fleet Command")
        self.command(False)
        for action in ("stats", "grant", "revoke", "list", "replay_scout", "home_status"):
            self.assertEqual(authorize(123, 2, [99], action, role_id=99), DENIED)
        self.assertEqual(authorize(123, 2, [98], "route"), DENIED)
        self.assertIsNone(authorize(123, 2, [99], "route"))
        self.command(True)
        self.assertIsNone(authorize(123, 1, [], "replay_scout"))
        self.assertIsNone(authorize(123, 1, [], "home_status"))
        authorize(123, 1, [], "revoke", role_id=99)
        self.command(False)
        for action in ("route", "staging", "selection"):
            self.assertEqual(authorize(123, 2, [99], action), DENIED)
        self.assertEqual(DailyUsage.objects.get().count, 1)

    def test_boundaries(self):
        for role in (None, 123):
            authorize(123, 1, [], "grant", role_id=role)
        self.assertFalse(RouteRole.objects.exists())
        for guild in (None, 999):
            self.assertEqual(authorize(guild, 1, [], "stats"), DENIED)
        with override_settings(ROUTEFINDER_COMMAND_GROUP=""):
            self.assertEqual(authorize(123, 1, [], "stats"), DENIED)
        self.user.is_active = False
        self.assertEqual(authorize(123, 1, [], "stats"), DENIED)
        self.user.is_active = True
        self.user.has_perm.return_value = False
        self.assertEqual(authorize(123, 1, [], "route"), DENIED)
        self.auth.get_auth_user.side_effect = LookupError
        self.assertEqual(authorize(123, 1, [], "grant", role_id=99), DENIED)

    def test_report_and_windows(self):
        self.assertIn("No RouteFinder usage", authorize(123, 1, [], "stats"))
        for key in ("route", "route", "selection", "staging"):
            self.assertIsNone(authorize(123, 2, [], key))
        today = datetime.now(timezone.utc).date()
        for guild, day in [(999, today), (123, today-timedelta(days=1))]:
            DailyUsage.objects.create(guild_id=guild, discord_id=5, command="route", day=day, count=10)
        result = authorize(123, 1, [], "stats", days=1)
        self.assertIn("Users: 1 · Actions: 4", result)
        self.assertIn("<@2> · 2 / 1 / 1 · **4**", result)
        result = authorize(123, 1, [], "stats")
        self.assertIn("Users: 2 · Actions: 14", result)
        self.assertLess(result.index("<@5>"), result.index("<@2>"))
        for uid in range(20, 40):
            authorize(123, uid, [], "route")
        self.assertIn("Page 2/2", authorize(123, 1, [], "stats", page=2))

    def test_registered_command_payload(self):
        async def run():
            bot = discord.Bot(intents=discord.Intents.none())
            with patch("routefinder.cogs.routes.system_catalog", return_value=["A"]):
                bot.add_cog(RouteFinderCog(bot))
            group, = bot.pending_application_commands
            options = {cmd["name"]: cmd["options"] for cmd in group.to_dict()["options"]}
            self.assertEqual(options["access"][1]["type"], discord.SlashCommandOptionType.role.value)
            self.assertEqual(options["stats"][0]["max_value"], 365)
            self.assertEqual([o["name"] for o in options["home_status"]], ["publish", "full_route"])
            self.assertEqual(options["replay_scout"][0]["max_value"], 24)
            self.assertEqual([o["name"] for o in options["replay_scout"]], ["hours", "hub", "publish"])
            self.assertTrue(options["brothel"][0]["required"])
            self.assertTrue(options["brothel"][0]["autocomplete"])
            self.assertEqual([o["name"] for o in options["brothel"]], ["origin", "ship_size"])
        asyncio.run(run())

    @override_settings(ROUTEFINDER_HOME="Home")
    def test_brothel_uses_pilot_access_and_user_origin(self):
        async def run():
            ctx = Mock(guild_id=123, author=Mock(id=42, roles=[]), defer=AsyncMock())
            ctx.followup.send = AsyncMock()
            with patch("routefinder.cogs.routes.system_catalog", return_value=["A"]):
                cog = RouteFinderCog(Mock())
            with patch("routefinder.cogs.routes.authorize", side_effect=[DENIED, None]) as auth, \
                    patch("routefinder.cogs.routes.calculate", return_value="Test route") as calc:
                for _ in range(2):
                    await RouteFinderCog.brothel.callback(cog, ctx, "Somewhere", "medium")
                auth.assert_called_with(123, 42, [], "route")
                calc.assert_called_once_with(42, 123, "Somewhere", "Home", "medium",
                                             False, True, include_motd=False)
                self.assertTrue(ctx.followup.send.await_args.kwargs["ephemeral"])
        asyncio.run(run())

    def test_commands_and_private_denial(self):
        self.assertEqual({cmd.name for cmd in RouteFinderCog.routefinder.subcommands},
                         {"route", "staging", "stats", "access", "brothel", "replay_scout", "home_status"})
        async def run():
            ctx = Mock(guild_id=123)
            ctx.followup.send = AsyncMock()
            ctx.user = SimpleNamespace(id=2, roles=[])
            ctx.response.defer = AsyncMock()
            with patch("routefinder.cogs.routes.authorize", return_value=DENIED), \
                    patch("routefinder.cogs.routes.staging_detail") as detail:
                view = StagingView(2, 123, "A", "large", True, [("B", "", 1)])
                view.select = SimpleNamespace(values=["B"])
                await view.select_route(ctx)
                detail.assert_not_called()
                self.assertTrue(ctx.followup.send.call_args.kwargs["ephemeral"])
                self.assertFalse(await check_access(ctx, ctx.user, "stats"))
        asyncio.run(run())
