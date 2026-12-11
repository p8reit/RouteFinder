import logging

import discord
from discord.ext import commands
from asgiref.sync import sync_to_async
from django.conf import settings

from routefinder.service import calculate
from routefinder.systems import search_systems, system_catalog

logger = logging.getLogger(__name__)


async def system_autocomplete(ctx: discord.AutocompleteContext):
    try:
        return search_systems(ctx.value or "")
    except Exception as exc:
        logger.error("RouteFinder autocomplete failed: %s", type(exc).__name__)
        return []


class RouteFinderCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # AuthBot loads extensions synchronously before connecting to Discord.
        names = system_catalog()
        logger.info("RouteFinder cached %d solar systems", len(names))

    routefinder = discord.SlashCommandGroup(
        "routefinder", "Plan EVE routes",
        guild_ids=[int(settings.DISCORD_GUILD_ID)],
    )

    @routefinder.command(name="route", description="Compare gates and available wormhole routes")
    async def route(self, ctx: discord.ApplicationContext,
                    origin: discord.Option(str, autocomplete=system_autocomplete),
                    destination: discord.Option(str, autocomplete=system_autocomplete),
                    ship_size: discord.Option(str, choices=["small", "medium", "large", "xlarge"]) = "xlarge",
                    full_route: discord.Option(bool, description="Show every system along the route") = False,
                    use_bridges: discord.Option(bool, description="Include mapped Ansiblex jump bridges") = True):
        await ctx.defer(ephemeral=True)
        try:
            result = await sync_to_async(calculate)(ctx.author.id, ctx.guild_id, origin, destination, ship_size, full_route, use_bridges)
        except Exception as exc:
            logger.error("RouteFinder calculation failed: %s", type(exc).__name__)
            result = "RouteFinder could not calculate the route. Contact an administrator."
        # Keep all results private, including follow-up chunks.
        chunk = ""
        for line in result.splitlines():
            if len(chunk) + len(line) + 1 > 1900:
                await ctx.followup.send(chunk, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
                chunk = ""
            chunk += line + "\n"
        if chunk:
            await ctx.followup.send(chunk, ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


def setup(bot):
    bot.add_cog(RouteFinderCog(bot))
