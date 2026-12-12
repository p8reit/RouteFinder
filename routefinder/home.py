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
    # Keep alternate entrances even when no trade hub's shortest route uses them.
    holes = [edge for edge in edges if edge.source == "wanderer"]
    for start in sorted({edge.origin for edge in holes} - {target}):
        path = find_route(holes, start, target, **options)
        if path:
            paths[start] = path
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
        destinations.update(key for key in paths if isinstance(key, int))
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
    if state == previous:
        return state, None
    title = f"**Brothel · {home}** · {size}"
    if not state:
        return state, f"{title} · No route"
    distances = {name: len(path) if path is not None else "—"
                 for name, path in paths.items() if isinstance(name, str)}
    jumps = " · ".join(f"{name} {count}" for name, count in distances.items() if name not in HUBS)
    scout = " · ".join(f"{name} {distances[name]}" for name in HUBS)
    lines = [title, "Jumps · " + jumps, "Scout · " + scout]
    changed = [key for key in state if state[key] != previous.get(key)]
    added = [key for key in changed if key not in previous]
    # A shared last hop can change all eight routes at once. Post one example.
    if not previous:
        selected = [next(iter(state))]
    else:
        selected = [hub for hub in HUBS if hub in added]
        if not selected:
            selected = (added or changed or list(state))[:1]
        closed = [hub for hub in HUBS if hub in previous and hub not in state]
        if closed:
            lines.append("Scout exit lost · " + ", ".join(closed))
        lost = sum(isinstance(k, int) and k not in state for k in previous)
        if lost:
            lines.append(f"Mapped systems disconnected · {lost}")
    for key in selected:
        lines.append(compact_path(key, paths[key], names))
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
        if len(message) > 2000:
            message = "\n".join(message.splitlines()[:3]) + "\nFull route · /routefinder brothel"
        await channel.send(message, allowed_mentions=discord.AllowedMentions.none())
        await cache.aset(key, state, timeout=None)
