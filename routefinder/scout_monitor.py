"""AuthBot delivery for explicitly authorized Scout alert channels."""
import logging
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
from .scout_alerts import signature_candidates, alert_rules, grouped_alerts
from .embeds import scout_multi_embed

HUBS = ("Thera", "Turnur")
logger = logging.getLogger(__name__)


def shared_snapshot(config, rules):
    from eve_sde.models import SolarSystem

    close_old_connections()
    try:
        now = datetime.now(timezone.utc)
        origins = {}
        for rule in rules:
            origin = SolarSystem.objects.get(name__iexact=rule["origin"])
            origins[rule["origin"]] = (origin.id, origin.name)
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
        return candidates, edges, origins, allowed, names, now
    finally:
        close_old_connections()


def snapshot(config):
    """Keep the original single-origin diagnostic API available."""
    rules = alert_rules(config)
    if len(rules) != 1:
        raise ValueError("Use shared_snapshot for multiple Scout origins")
    candidates, edges, origins, allowed, names, now = shared_snapshot(config, rules)
    origin_id, origin_name = origins[rules[0]["origin"]]
    return candidates, edges, origin_id, origin_name, allowed, names, now


async def monitor_scout(bot):
    config = settings.ROUTEFINDER_SCOUT_ALERTS
    rules = alert_rules(config)
    guild_id = int(settings.DISCORD_GUILD_ID)
    channels = {}
    active_rules = []
    for rule in rules:
        channel_id = rule["channel_id"]
        channel = bot.get_channel(channel_id)
        if channel is None or getattr(getattr(channel, "guild", None), "id", None) != guild_id:
            logger.error("Scout alert channel %s unavailable in configured guild", channel_id)
            continue
        if channel.permissions_for(channel.guild.default_role).view_channel:
            logger.error("Scout alert channel %s must be private", channel_id)
            continue
        channels[channel_id] = channel
        active_rules.append(rule)
    if not active_rules:
        return

    # Keep the previous lock for a legacy single-rule config; multi-rule polls
    # share a single guild lock, not one provider request per origin.
    keys = {(r["channel_id"], r["origin"]):
            f"routefinder:scout:{guild_id}:{r['channel_id']}:{r['origin']}"
            for r in active_rules}
    lock = (next(iter(keys.values())) + ":poll" if "rules" not in config
            else f"routefinder:scout:{guild_id}:multi:poll")
    if not await cache.aadd(lock, 1, timeout=290):
        return
    candidates, edges, origins, allowed, names, now = await sync_to_async(
        shared_snapshot, thread_sensitive=False)(config, active_rules)
    previous = {key: await cache.aget(value, None) for key, value in keys.items()}
    states, groups = grouped_alerts(active_rules, candidates, edges, origins, previous,
                                    now=now, allowed_maps=allowed)
    for key, state in states.items():
        await cache.aset(keys[key], state, timeout=None)

    delivered = 0
    for (channel_id, identity), (candidate, edge, rows) in groups.items():
        hub, destination, sig = candidate
        embed = scout_multi_embed(hub, names.get(destination, destination), edge.max_size,
                                  sig, [(name, gates, combined)
                                        for _, name, gates, combined in rows], now)
        try:
            await channels[channel_id].send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as exc:
            logger.warning("Scout alert delivery failed for channel %s (HTTP %s)",
                           channel_id, exc.status)
            continue
        for key, _, _, _ in rows:
            states[key].add(identity)
            await cache.aset(keys[key], states[key], timeout=None)
        delivered += 1
    logger.info("Scout poll: %s active signatures, %s rules, %s new channel alerts, %s delivered",
                len(candidates), len(active_rules), len(groups), delivered)
