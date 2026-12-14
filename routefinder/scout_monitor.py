"""AuthBot delivery for explicitly authorized Scout alert channels."""
from datetime import datetime, timezone

import discord
from asgiref.sync import sync_to_async
from django.apps import apps
from django.conf import settings
from django.core.cache import cache
from django.db import close_old_connections

from .evescout import load_signatures
from .sde import load_gates
from .wanderer import load_connections, resolve_map_id
from .scout_alerts import signature_candidates, new_alerts

HUBS = ("Thera", "Turnur")


def snapshot(config):
    from eve_sde.models import SolarSystem

    close_old_connections()
    try:
        now = datetime.now(timezone.utc)
        origin = SolarSystem.objects.get(name__iexact=config["origin"])
        hubs = dict(SolarSystem.objects.filter(name__in=HUBS).values_list("id", "name"))
        if set(hubs.values()) != set(HUBS):
            raise ValueError("Missing Scout hub systems")
        candidates = signature_candidates(load_signatures(now=now), hubs)
        edges = list(load_gates())
        allowed = set()
        # The administrator explicitly approves these maps for this channel.
        maps = config["maps"]
        if not maps:
            raise ValueError("At least one authorized map is required")
        model = apps.get_model("wanderer", "WandererManagedMap")
        for item in maps:
            base = item["base_url"].rstrip("/")
            slug = item["slug"]
            record = model.objects.get(wanderer_url__in=[base, base + "/"], map_slug=slug)
            token = record.map_api_key
            map_id = resolve_map_id(base, slug, token)
            mapped, _ = load_connections(base, map_id, token, now=now)
            edges.extend(e for e in mapped if e.source == "bridge")
            allowed.add(map_id)
        names = dict(SolarSystem.objects.filter(
            id__in={e.destination for e in candidates.values()}).values_list("id", "name"))
        return candidates, edges, origin.id, origin.name, allowed, names, now
    finally:
        close_old_connections()


async def monitor_scout(bot):
    config = settings.ROUTEFINDER_SCOUT_ALERTS
    channel_id = int(config["channel_id"])
    guild_id = int(settings.DISCORD_GUILD_ID)
    channel = bot.get_channel(channel_id)
    if channel is None or getattr(getattr(channel, "guild", None), "id", None) != guild_id:
        raise ValueError("Scout alert channel unavailable")
    # Fail closed on obviously public channels. Operator must also verify role overrides.
    if channel.permissions_for(channel.guild.default_role).view_channel:
        raise ValueError("Scout alert channel must be private")
    max_jumps = int(config.get("max_jumps", 15))
    if max_jumps < 0:
        raise ValueError("Invalid Scout distance threshold")
    key = f"routefinder:scout:{guild_id}:{channel_id}:{config['origin']}"
    if not await cache.aadd(key + ":poll", 1, timeout=290):
        return
    candidates, edges, origin, origin_name, allowed, names, now = await sync_to_async(
        snapshot, thread_sensitive=False)(config)
    previous = await cache.aget(key, None)
    current, alerts = new_alerts(candidates, previous, edges, origin, now=now,
                                 allowed_maps=allowed, max_jumps=max_jumps)
    # Persist each successful delivery so partial failures do not replay it.
    seen = set() if previous is None else set(previous) & current
    pending = {identity for identity, *_ in alerts}
    seen.update(current - pending)
    await cache.aset(key, seen, timeout=None)
    for identity, (hub, destination, sig), edge, gates, combined in alerts:
        baseline = "no gate route" if gates is None else f"{gates} gates"
        text = (f"**{hub} · {names.get(destination, destination)} · {edge.max_size}**\n"
                f"{origin_name} · **{combined} jumps** (gates + Ansiblex; {baseline})\n"
                f"Hub signature · {sig}\n"
                "Verify Ansiblex access · Scout first · Check mass and life")
        await channel.send(text, allowed_mentions=discord.AllowedMentions.none())
        seen.add(identity)
        await cache.aset(key, seen, timeout=None)
