"""Public Scout proximity pings. Configure independent, guild-scoped watchers."""
import hashlib
import json
import logging
import math
from datetime import datetime, timezone

import discord
from asgiref.sync import sync_to_async
from django.apps import apps
from django.conf import settings
from django.core.cache import cache
from django.db import close_old_connections

from . import evescout
from .sde import load_gates

logger = logging.getLogger(__name__)
METERS_PER_LY = 9_460_000_000_000_000
LEGACY_FIELDS = (
    "system_id", "discord_channel_id", "ping_for_thera", "ping_for_turnur",
    "always_ping", "ping_type", "min_ping_distance_jump", "min_ping_distance_ly",
    "ping_here_under_distance_jump", "ping_here_under_distance_ly",
    "ping_everyone_under_distance_jump", "ping_everyone_under_distance_ly",
)


def legacy_pingers():
    """One-time read-only export, run while aa-evescout is installed."""
    model = apps.get_model("evescout", "SignaturePinger")
    return list(model.objects.order_by("pk").values(*LEGACY_FIELDS))


def _in_range(pinger, prefix, jumps, ly):
    for metric, distance in (("jump", jumps), ("ly", ly)):
        limit = pinger.get(f"{prefix}_{metric}")
        if limit is not None and distance is not None and distance <= limit:
            if prefix == "min_ping_distance" or limit > 0:
                return True
    return False


def candidate_messages(pinger, holes, systems, distances):
    """Return stable keys and Discord messages for this watcher's matching entrances."""
    watch = systems.get(pinger.get("system_id"))
    notices = {}
    for hole in holes:
        if not pinger.get(f"ping_for_{hole.hub_name.lower()}", True):
            continue
        entrance = systems.get(hole.system_id)
        if entrance is None or entrance.is_triglavian_space or entrance.is_wh_space:
            continue
        jumps = distances.get(hole.system_id)
        ly = None
        if watch and jumps is not None and not (watch.is_wh_space or watch.is_triglavian_space):
            positions = (watch.x, watch.y, watch.z, entrance.x, entrance.y, entrance.z)
            if None not in positions:
                ly = math.dist(positions[:3], positions[3:]) / METERS_PER_LY
        if not pinger.get("always_ping") and not _in_range(pinger, "min_ping_distance", jumps, ly):
            continue
        mention = str(pinger.get("ping_type", "")).strip()
        for override in ("everyone", "here"):
            if _in_range(pinger, f"ping_{override}_under_distance", jumps, ly):
                mention = "@" + override
                break
        if mention not in ("@here", "@everyone"):
            mention = ""
        key = hole.id or f"{hole.hub_id}/{hole.hub_signature}/{hole.system_id}/{hole.signature}"
        distance = f"{jumps}j" if jumps is not None else "no gate route"
        distance = f"{distance} from {watch.name} · " if watch else ""
        text = (f"**{hole.hub_name}** · {entrance.name} `{hole.signature}` · "
                f"{distance}{hole.max_ship_size} · "
                f"expires <t:{int(hole.expires_at.timestamp())}:R>")
        notices[key] = ((mention + " " if mention else "") + text, bool(mention))
    return notices


def proximity_snapshot(pingers, holes):
    """Batch one SDE load and one BFS per distinct watched origin, off the bot loop."""
    from eve_sde.models import SolarSystem
    from .scout_catalog import gate_distances

    close_old_connections()
    try:
        origins = {p["system_id"] for p in pingers if p.get("system_id")}
        ids = origins | {h.system_id for h in holes}
        systems = SolarSystem.objects.in_bulk(ids)
        gates = load_gates()
        distances = {origin: gate_distances(gates, origin) for origin in origins}
        return [candidate_messages(p, holes, systems, distances.get(p.get("system_id"), {})) for p in pingers]
    finally:
        close_old_connections()


def _watch_key(guild, mode, pinger):
    # Changing filters begins a new baseline. Identical duplicate rules coalesce.
    digest = hashlib.sha256(json.dumps(pinger, sort_keys=True).encode()).hexdigest()[:24]
    return f"routefinder:scout:{guild}:{mode}:{digest}"


async def _deliver(channel, key, candidates, preview):
    state = await cache.aget(key)
    active = set(candidates)
    if state is None:
        await cache.aset(key, sorted(active), timeout=None)
        return
    seen = active.intersection(state)
    if seen != set(state):
        await cache.aset(key, sorted(seen), timeout=None)
    for signature in sorted(active - seen):
        text, mention = candidates[signature]
        if preview:
            logger.info("Scout preview channel %d: %s", channel.id, text)
        else:
            await channel.send(text, allowed_mentions=discord.AllowedMentions(
                everyone=mention, users=False, roles=False, replied_user=False))
        seen.add(signature)
        await cache.aset(key, sorted(seen), timeout=None)


async def monitor_proximity(bot, holes=None):
    config = settings.ROUTEFINDER_SCOUT_ALERTS
    mode = config["mode"]
    if mode not in ("live", "preview"):
        raise ValueError("Invalid RouteFinder Scout mode")
    guild_id = int(settings.DISCORD_GUILD_ID)
    if not await cache.aadd(f"routefinder:scout:poll:{guild_id}:{mode}", 1, timeout=110):
        return
    if holes is None:
        holes = await sync_to_async(evescout.load_holes, thread_sensitive=False)(
            now=datetime.now(timezone.utc))
    channels, pingers = [], []
    for pinger in config["pingers"]:
        channel = bot.get_channel(int(pinger["discord_channel_id"]))
        if channel is None or getattr(getattr(channel, "guild", None), "id", None) != guild_id:
            logger.warning("Scout watcher channel unavailable in configured guild")
            continue
        if not pinger.get("system_id") and not pinger.get("always_ping"):
            logger.warning("Scout watcher has no origin system")
            continue
        channels.append(channel)
        pingers.append(pinger)
    if not pingers:
        return
    candidates = await sync_to_async(proximity_snapshot, thread_sensitive=False)(pingers, holes)
    for channel, pinger, matches in zip(channels, pingers, candidates, strict=True):
        try:
            await _deliver(channel, _watch_key(guild_id, mode, pinger), matches, mode == "preview")
        except (discord.HTTPException, OSError) as exc:
            logger.warning("Scout delivery failed for channel %d (%s)", channel.id, type(exc).__name__)
