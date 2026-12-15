import logging
from io import BytesIO

import discord
from discord.ext import commands, tasks
from asgiref.sync import sync_to_async
from django.conf import settings

from routefinder.access import authorize
from routefinder.home import monitor_home, home_status
from routefinder.scout_monitor import monitor_scout, replay_scout
from routefinder.service import calculate
from routefinder.embeds import notification, reply_embeds
from routefinder.motd import RouteOutput
from routefinder.staging import staging_routes, staging_detail
from routefinder.systems import search_systems, system_catalog

logger = logging.getLogger(__name__)


async def system_autocomplete(ctx: discord.AutocompleteContext):
    try:
        return search_systems(ctx.value or "")
    except Exception as exc:
        logger.error("RouteFinder autocomplete failed: %s", type(exc).__name__)
        return []


async def send_private(ctx, result):
    export = result if isinstance(result, RouteOutput) else None
    result = export.text if export else result
    for embed in reply_embeds(result):
        await ctx.followup.send(embed=embed, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
    if export:
        await ctx.followup.send(
            embed=notification("In-game route export",
                "Open the MOTD source file and copy into the fleet MOTD Source editor. "
                "Plain text is available for chat. Share private routes only with authorized pilots."),
            files=[discord.File(BytesIO(export.motd.encode("utf-8")), filename="routefinder-motd.txt"),
                   discord.File(BytesIO(export.plain.encode("utf-8")), filename="routefinder-chat.txt")],
            ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


async def check_access(ctx, member, action, **options):
    try:
        reply = await sync_to_async(authorize)(
            ctx.guild_id, member.id, [role.id for role in member.roles], action, **options)
    except Exception as exc:
        logger.error("RouteFinder access check failed: %s", type(exc).__name__)
        reply = "RouteFinder access unavailable. Contact an administrator."
    if reply is not None:
        await send_private(ctx, reply)
        return False
    return True


class StagingView(discord.ui.View):
    def __init__(self, owner, guild_id, origin, ship_size, use_bridges, rows, motd=False):
        super().__init__(timeout=600)
        self.owner = owner
        self.guild_id = guild_id
        self.origin = origin
        self.ship_size = ship_size
        self.use_bridges = use_bridges
        self.motd = motd
        select = discord.ui.Select(placeholder="View route", options=[
            discord.SelectOption(label=row[0], value=row[0],
                                 description=f"{row[2]} jumps" if row[2] is not None else "No route")
            for row in rows
        ])
        select.callback = self.select_route
        self.add_item(select)
        self.select = select

    async def select_route(self, interaction):
        if interaction.user.id != self.owner or interaction.guild_id != self.guild_id:
            await interaction.response.send_message(embed=notification("RouteFinder access", "Run your own staging search."), ephemeral=True)
            return
        destination = self.select.values[0]
        await interaction.response.defer(ephemeral=True, invisible=False)
        if not await check_access(interaction, interaction.user, "selection"):
            return
        try:
            result = await sync_to_async(staging_detail)(
                self.owner, self.guild_id, self.origin, destination, self.ship_size, self.use_bridges, include_motd=self.motd)
        except Exception as exc:
            logger.error("RouteFinder staging detail failed: %s", type(exc).__name__)
            result = "Route unavailable. Please try again."
        await send_private(interaction, result)


class RouteFinderCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # AuthBot loads extensions synchronously before connecting to Discord.
        names = system_catalog()
        logger.info("RouteFinder cached %d solar systems", len(names))

    @commands.Cog.listener()
    async def on_ready(self):
        if getattr(settings, "ROUTEFINDER_HOME_ALERTS", None) and not self.watch_home.is_running():
            self.watch_home.start()
        if getattr(settings, "ROUTEFINDER_SCOUT_ALERTS", None) and not self.watch_scout.is_running():
            self.watch_scout.start()

    def cog_unload(self):
        self.watch_home.cancel()
        self.watch_scout.cancel()

    @tasks.loop(minutes=5)
    async def watch_scout(self):
        try:
            await self.bot.wait_until_ready()
            await monitor_scout(self.bot)
        except Exception as exc:
            logger.error("RouteFinder Scout monitor failed (%s), retrying next poll", type(exc).__name__)

    @tasks.loop(minutes=2)
    async def watch_home(self):
        try:
            await self.bot.wait_until_ready()
            await monitor_home(self.bot)
        except Exception as exc:
            logger.error("RouteFinder home monitor failed (%s), retrying next poll", type(exc).__name__)

    routefinder = discord.SlashCommandGroup(
        "routefinder", "Plan EVE routes",
        guild_ids=[int(settings.DISCORD_GUILD_ID)],
    )

    @routefinder.command(name="home_status", description="Command only: show or publish current Brothel routes")
    async def home_status_command(self, ctx: discord.ApplicationContext,
                    publish: discord.Option(bool, description="Publish to configured home channel") = False,
                    full_route: discord.Option(bool, description="Include detailed routes from all origins") = False):
        await ctx.defer(ephemeral=True)
        if not await check_access(ctx, ctx.author, "home_status"):
            return
        try:
            result = await home_status(self.bot, ctx, publish, full_route)
        except Exception as exc:
            logger.error("Home status failed: %s", type(exc).__name__)
            result = "Home status failed. Check provider and bot logs."
        await send_private(ctx, result)

    @routefinder.command(name="replay_scout", description="Command only: replay recent active Scout signatures")
    async def replay_scout_command(self, ctx: discord.ApplicationContext,
                    hours: discord.Option(int, description="Hours since discovery", min_value=1, max_value=24) = 1,
                    hub: discord.Option(str, choices=["Both", "Thera", "Turnur"]) = "Both",
                    publish: discord.Option(bool, description="Publish to configured channels instead of private preview") = False):
        await ctx.defer(ephemeral=True)
        if not await check_access(ctx, ctx.author, "replay_scout"):
            return
        try:
            result = await replay_scout(self.bot, ctx, hours, hub, publish)
        except Exception as exc:
            logger.error("Scout replay failed: %s", type(exc).__name__)
            result = "Scout replay failed. Check provider and bot logs."
        await send_private(ctx, result)

    @routefinder.command(name="stats", description="Command only: private RouteFinder usage by pilot")
    async def stats(self, ctx: discord.ApplicationContext,
                    days: discord.Option(int, description="UTC days including today (default 30)", min_value=1, max_value=365) = 30,
                    page: discord.Option(int, description="Page of 20 users", min_value=1) = 1):
        await ctx.defer(ephemeral=True)
        await check_access(ctx, ctx.author, "stats", days=days, page=page)

    @routefinder.command(name="access", description="Command only: manage Discord roles for route and staging")
    async def access(self, ctx: discord.ApplicationContext,
                     action: discord.Option(str, description="Manage routing access", choices=["grant", "revoke", "list"]),
                     role: discord.Option(discord.Role, description="Required for grant and revoke", required=False) = None):
        await ctx.defer(ephemeral=True)
        if role is not None and role.guild.id != ctx.guild_id:
            await send_private(ctx, "Select a role from this server.")
            return
        await check_access(ctx, ctx.author, action, role_id=role.id if role else None)

    @routefinder.command(name="route", description="Find a route using gates, wormholes and optional Ansiblex links")
    async def route(self, ctx: discord.ApplicationContext,
                    origin: discord.Option(str, autocomplete=system_autocomplete),
                    destination: discord.Option(str, autocomplete=system_autocomplete),
                    ship_size: discord.Option(str, choices=["small", "medium", "large", "xlarge"]) = "xlarge",
                    full_route: discord.Option(bool, description="Show every system, route comparisons and source details") = False,
                    use_bridges: discord.Option(bool, description="Include mapped Ansiblex jump bridges") = True,
                    motd: discord.Option(bool, description="Include EVE MOTD and chat exports") = False):
        await self.send_route(ctx, origin, destination, ship_size, full_route, use_bridges, motd)

    @routefinder.command(name="brothel", description="Find your way home to the Brothel")
    async def brothel(self, ctx: discord.ApplicationContext,
                      origin: discord.Option(str, autocomplete=system_autocomplete),
                      ship_size: discord.Option(str, choices=["small", "medium", "large", "xlarge"]) = "xlarge"):
        home = getattr(settings, "ROUTEFINDER_HOME", "")
        if not home:
            await ctx.respond(embed=notification("RouteFinder", "The home system is not configured."), ephemeral=True)
            return
        await self.send_route(ctx, origin, home, ship_size, False, True, False)

    async def send_route(self, ctx, origin, destination, ship_size, full_route, use_bridges, motd):
        await ctx.defer(ephemeral=True)
        if not await check_access(ctx, ctx.author, "route"):
            return
        try:
            result = await sync_to_async(calculate)(ctx.author.id, ctx.guild_id, origin, destination, ship_size, full_route, use_bridges, include_motd=motd)
        except Exception as exc:
            logger.error("RouteFinder calculation failed: %s", type(exc).__name__)
            result = "RouteFinder could not calculate the route. Contact an administrator."
        await send_private(ctx, result)


    @routefinder.command(name="staging", description="Rank configured staging systems by jump distance")
    async def staging(self, ctx: discord.ApplicationContext,
                      origin: discord.Option(str, autocomplete=system_autocomplete),
                      ship_size: discord.Option(str, choices=["small", "medium", "large", "xlarge"]) = "xlarge",
                      use_bridges: discord.Option(bool, description="Include mapped Ansiblex jump bridges") = True,
                    motd: discord.Option(bool, description="Include EVE MOTD and chat exports") = False):
        await ctx.defer(ephemeral=True)
        if not await check_access(ctx, ctx.author, "staging"):
            return
        try:
            result = await sync_to_async(staging_routes)(ctx.author.id, ctx.guild_id, origin, ship_size, use_bridges)
        except Exception as exc:
            logger.error("RouteFinder staging failed: %s", type(exc).__name__)
            result = "Staging search failed. Contact an administrator."
        if isinstance(result, str):
            await send_private(ctx, result)
            return
        origin, rows, notices = result
        if not rows:
            await send_private(ctx, "No valid staging destinations.")
            return
        for offset in range(0, len(rows), 10):
            page = rows[offset:offset+10]
            lines = [f"**Enemy staging from {origin}** ({offset+1}–{offset+len(page)} of {len(rows)})"]
            for index, (system, label, jumps, gates, bridges, holes) in enumerate(page, offset+1):
                label = discord.utils.escape_markdown(label)
                detail = "No route" if jumps is None else f"**{jumps} jumps** · {gates}G/{bridges}B/{holes}W"
                lines.append(f"{index}. **{system}** — {label}: {detail}")
            lines.append("G = gates, B = Ansiblex, W = wormholes. Verify connections and access.")
            if offset == 0:
                lines.extend(notices)
            await ctx.followup.send(embed=notification(lines[0].replace("**", ""), "\n".join(lines[1:])), ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none(),
                view=StagingView(ctx.author.id, ctx.guild_id, origin, ship_size, use_bridges, page, motd=motd))


def setup(bot):
    bot.add_cog(RouteFinderCog(bot))
