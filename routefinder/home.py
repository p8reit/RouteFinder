"""Monitor one explicitly published home map from AuthBot."""
import hashlib
from datetime import datetime, timezone

import discord
from asgiref.sync import sync_to_async
from django.apps import apps
from django.conf import settings
from django.core.cache import cache
from django.db import close_old_connections

from .engine import find_route
from .embeds import home_embed
from .evescout import load_signatures
from .sde import load_gates
from .wanderer import load_connections, resolve_map_id

HUBS = ("Thera", "Turnur")
DEFAULT_ORIGINS = ("C-N4OD", "Jita", "Amarr", "Dodixie", "Rens", "Hek")


def home_paths(edges, systems, origins, home, map_id, size, now):
    # Provider row ordering must not change the selected path on equal distances.
    edges = sorted(edges, key=lambda e: (e.origin, e.destination, e.source, e.signature or ""))
    options = dict(now=now, ship_size=size, allowed_maps={map_id},
                   allow_mapped_lifetime=True, use_bridges=True)
    target = systems[home]
    paths = {name: find_route(edges, systems[name], target, **options) for name in origins}
    # Track Scout exits independently even when the overall shortest route uses gates.
    for hub in HUBS:
        start = systems[hub]
        exits = (edge for edge in edges if edge.origin != start or edge.source == "scout")
        paths[hub] = find_route(exits, start, target, **options)
    return paths


def snapshot(config):
    from eve_sde.models import SolarSystem

    home = settings.ROUTEFINDER_HOME
    origins = tuple(config.get("origins", DEFAULT_ORIGINS))
    size = config.get("ship_size", "xlarge")
    if not origins or len(origins) > 25 or size not in ("small", "medium", "large", "xlarge"):
        raise ValueError("Invalid home route settings")
    close_old_connections()
    try:
        # The operator authorizes this exact site and map for this channel.
        model = apps.get_model("wanderer", "WandererManagedMap")
        base = config["base_url"].rstrip("/")
        slug = config["slug"]
        record = model.objects.get(wanderer_url__in=[base, base + "/"], map_slug=slug)
        if record.wanderer_url.rstrip("/") != base or record.map_slug != slug:
            raise ValueError("Home map mismatch")
        token = record.map_api_key
        systems = dict(SolarSystem.objects.filter(
            name__in=[home, *origins, *HUBS]).values_list("name", "id"))
        gates = load_gates()
        map_id = resolve_map_id(base, slug, token)
        mapped, _ = load_connections(base, map_id, token, now=datetime.now(timezone.utc))
        scout = load_signatures(now=datetime.now(timezone.utc))
        paths = home_paths(gates + mapped + scout, systems, origins, home, map_id, size,
                           datetime.now(timezone.utc))
        destinations = {edge.destination for path in paths.values() if path for edge in path}
        names = dict(SolarSystem.objects.filter(id__in=destinations).values_list("id", "name"))
        return paths, names
    finally:
        close_old_connections()


def compact_path(start, path, names):
    parts = [names.get(start, start)]
    gates = 0
    for edge in path:
        if edge.source == "gate":
            gates += 1
            continue
        if gates:
            parts.append(f"{gates}G → {names[edge.origin]}")
            gates = 0
        label = "Ansiblex" if edge.source == "bridge" else (
            f"`{edge.signature}`" if edge.signature else "SCAN")
        parts.append(f"{label} → {names[edge.destination]}")
    if gates:
        parts.append(f"{gates}G → {names[path[-1].destination]}")
    return " · ".join(parts)


def changes(paths, names, home, size, previous):
    state = {}
    for origin, path in paths.items():
        if path is not None:
            # Ignore rolling provider timestamps. Signatures and ship limits matter.
            steps = [(e.origin, e.destination, e.source, e.signature, e.max_size) for e in path]
            state[origin] = hashlib.sha256(repr(steps).encode()).hexdigest()
    # Older snapshots also contain map-only system IDs. Ignore those at upgrade.
    previous = {origin: digest for origin, digest in previous.items() if origin in paths}
    if state == previous:
        return state, None
    title = f"**Brothel · {home}** · {size}"
    if not state:
        return state, f"{title} · No route"
    changed = [origin for origin in paths if state.get(origin) != previous.get(origin)]
    lines = [title]
    distances = {origin: len(path) if path is not None else "—" for origin, path in paths.items()}
    lines.append("Jumps · " + " · ".join(
        f"{origin} {distance}" for origin, distance in distances.items() if origin not in HUBS))
    lines.append("Scout · " + " · ".join(f"{hub} {distances[hub]}" for hub in HUBS))
    if previous:
        events = []
        for origin in changed:
            if origin not in state:
                label = "Scout exit lost" if origin in HUBS else "route lost"
            elif origin not in previous:
                label = "route opened"
            else:
                label = "route updated"
            events.append(f"{origin} {label}")
        lines.append(" · ".join(events))
    visible = [origin for origin in changed if origin in state]
    if visible:
        origin = visible[0]
        lines.append(compact_path(origin, paths[origin], names))
    lines.append("Scout first · Check mass and life")
    return state, "\n".join(lines)


async def monitor_home(bot):
    config = settings.ROUTEFINDER_HOME_ALERTS
    channel_id = int(config["channel_id"])
    guild_id = int(settings.DISCORD_GUILD_ID)
    channel = bot.get_channel(channel_id)
    if channel is None or channel.guild.id != guild_id or channel.id != channel_id:
        raise ValueError("Home channel unavailable")
    home = settings.ROUTEFINDER_HOME
    size = config.get("ship_size", "xlarge")
    key = f"routefinder:home:{guild_id}:{channel_id}:{home}:{size}"
    if not await cache.aadd(key + ":poll", 1, timeout=110):
        return
    paths, names = await sync_to_async(snapshot, thread_sensitive=False)(config)
    previous = await cache.aget(key, {})
    state, message = changes(paths, names, home, size, previous)
    if message:
        await channel.send(embed=home_embed(message, now=datetime.now(timezone.utc)),
                           allowed_mentions=discord.AllowedMentions.none())
        await cache.aset(key, state, timeout=None)


async def home_status(bot, ctx, publish=False, full_route=False):
    """Send a fresh home snapshot without reading or changing monitor state."""
    config = getattr(settings, "ROUTEFINDER_HOME_ALERTS", None)
    if not config:
        return "Home alerts are not configured."
    guild_id = int(settings.DISCORD_GUILD_ID)
    channel_id = int(config["channel_id"])
    channel = bot.get_channel(channel_id)
    if (ctx.guild_id != guild_id or channel is None
            or channel.guild.id != guild_id or channel.id != channel_id):
        return "Home alert channel unavailable."
    if not channel.permissions_for(ctx.author).view_channel:
        return "You do not have access to the home alert channel."
    paths, names = await sync_to_async(snapshot, thread_sensitive=False)(config)
    home = settings.ROUTEFINDER_HOME
    size = config.get("ship_size", "xlarge")
    _, message = changes(paths, names, home, size, {})
    if message is None:
        message = f"**Brothel · {home}** · {size} · No route"
    now = datetime.now(timezone.utc)
    embed = home_embed(message, now=now)
    embed.set_footer(text="Manual status • Wanderer • EVE-Scout • Check mass and life")
    embeds = [embed]
    if full_route:
        from .embeds import reply_embeds
        lines = []
        for origin, path in paths.items():
            if path is None:
                lines.append(f"{origin}: No route")
            elif not path:
                lines.append(f"{origin}: Already home")
            else:
                lines.append(f"{origin} ({len(path)} jumps):")
                lines.extend(
                    f"{names.get(e.origin, origin if i == 0 else str(e.origin))} → "
                    f"{names.get(e.destination, str(e.destination))} · "
                    f"{e.source}" + (f" · {e.signature}" if e.signature else "")
                    for i, e in enumerate(path))
        embeds.extend(reply_embeds("\n".join(lines), "Brothel · Route details"))
    for item in embeds:
        if publish:
            await channel.send(embed=item, allowed_mentions=discord.AllowedMentions.none())
        else:
            await ctx.followup.send(embed=item, ephemeral=True,
                                    allowed_mentions=discord.AllowedMentions.none())
    return "Current Brothel status published." if publish else "Current Brothel status previewed."
