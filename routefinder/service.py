"""Alliance Auth integration with optional managed Wanderer maps."""
from datetime import datetime, timedelta, timezone

from .engine import find_route, SIZES
from .sde import load_gates
from .evescout import load_signatures
from .wanderer import load_connections, resolve_map_id, MAX_AGE
from .map_config import authorized_configs
from .formatting import route_lines
from .motd import route_export, RouteOutput


def permitted_maps(configs, group_ids):
    return [config for config in configs
            if set(config["group_ids"]).intersection(group_ids)]


def calculate(discord_id, guild_id, origin, destination, ship_size, full_route=False, use_bridges=True, *, include_motd=False):
    from django.db import close_old_connections

    close_old_connections()
    try:
        return _calculate(discord_id, guild_id, origin, destination, ship_size, full_route, use_bridges, include_motd=include_motd)
    finally:
        close_old_connections()


def _snapshot(discord_id, guild_id, origin, ship_size):
    from django.db import close_old_connections
    from django.conf import settings
    from allianceauth.services.modules.discord.models import DiscordUser
    from eve_sde.models import SolarSystem

    if guild_id is None or str(guild_id) != str(settings.DISCORD_GUILD_ID):
        return "RouteFinder is available only in the configured Auth Discord server."
    if ship_size not in SIZES or ship_size == "capital":
        return "Select small, medium, large or xlarge. Capital gate restrictions are not implemented."
    account = DiscordUser.objects.select_related("user").filter(uid=discord_id, user__is_active=True).first()
    if account is None or not account.user.has_perm("discord.access_discord"):
        return "An active authorized Alliance Auth Discord account is required."
    user_id = account.user_id
    notices = []
    try:
        configs = authorized_configs(account.user)
    except Exception:
        configs = []
        notices.append("Private map discovery unavailable; using public routing.")

    def resolve(name):
        matches = list(SolarSystem.objects.filter(name__iexact=name.strip()).values_list("id", "name")[:2])
        return matches[0] if len(matches) == 1 else None

    start = resolve(origin)
    if start is None:
        return "Unknown or ambiguous solar system. Enter its exact name."

    gates = load_gates()
    edges = list(gates)
    try:
        edges.extend(load_signatures(now=datetime.now(timezone.utc)))
    except Exception:
        notices.append("EVE Scout unavailable; results are incomplete.")
    allowed = set()
    for config in configs:
        try:
            map_id = config.get("map_id") or resolve_map_id(config["base_url"], config["slug"], config["token"])
            private, _ = load_connections(config["base_url"], map_id, config["token"],
                now=datetime.now(timezone.utc),
                max_age=timedelta(hours=config.get("max_age_hours", MAX_AGE.total_seconds() / 3600)))
            edges.extend(private)
            allowed.update(e.map_id for e in private)
        except Exception:
            notices.append("An authorized map is unavailable; results are incomplete.")

    # Recheck account and group authorization after network requests.
    close_old_connections()
    account = DiscordUser.objects.select_related("user").filter(uid=discord_id, user__is_active=True).first()
    if account is None or not account.user.has_perm("discord.access_discord"):
        return "Authorization changed. Please try again."
    if account.user_id != user_id:
        return "Authorization changed. Please try again."
    if configs:
        try:
            current = authorized_configs(account.user)
            unchanged = all(c in current for c in configs)
        except Exception:
            unchanged = False
        if not unchanged:
            edges = [e for e in edges if e.source not in ("wanderer", "bridge")]
            allowed.clear()
            notices.append("Private map authorization changed; using public routing.")

    return start, gates, edges, allowed, notices


def _calculate(discord_id, guild_id, origin, destination, ship_size, full_route=False, use_bridges=True, *, include_motd=False):
    from eve_sde.models import SolarSystem
    snapshot = _snapshot(discord_id, guild_id, origin, ship_size)
    if isinstance(snapshot, str):
        return snapshot
    start, gates, edges, allowed, notices = snapshot
    matches = list(SolarSystem.objects.filter(name__iexact=destination.strip()).values_list('id', 'name')[:2])
    if len(matches) != 1:
        return 'Unknown or ambiguous destination solar system.'
    end = matches[0]
    now = datetime.now(timezone.utc)
    options = dict(now=now, ship_size=ship_size)
    combined = find_route(edges, start[0], end[0], allowed_maps=allowed,
                          allow_mapped_lifetime=True, use_bridges=use_bridges, **options)
    lines = []
    if full_route:
        baseline = find_route(gates, start[0], end[0], gates_only=True, **options)
        public = find_route(edges, start[0], end[0], **options)
        def length(path):
            return "No route" if path is None else str(len(path)) + " jumps"
        lines = [f"**{start[1]} → {end[1]}** ({ship_size})",
                 f"Gates: {length(baseline)} | Public: {length(public)} | Authorized: {length(combined)}"]
    elif combined is None:
        lines.append(f"**{start[1]} → {end[1]}** · No route ({ship_size}, Zarzakh excluded)")

    if combined is not None:
        names = dict(SolarSystem.objects.filter(id__in=[e.destination for e in combined]).values_list("id", "name"))
        names[start[0]] = start[1]
        if full_route:
            if baseline is not None:
                lines.append(f"Jumps saved: **{len(baseline) - len(combined)}**")
            gate_count = sum(e.source == 'gate' for e in combined)
            bridge_count = sum(e.source == "bridge" for e in combined)
            lines.append(f"{gate_count} gate jumps · {bridge_count} Ansiblex jumps · {len(combined) - gate_count - bridge_count} wormhole jumps")
            if bridge_count:
                notices.append("Mapped Ansiblex links assume both directions are usable. Verify structure availability, ship mass and transit permissions.")
        lines.extend(route_lines(start[1], combined, names, full_route=full_route))
        sources = {e.source for e in combined}
        if full_route:
            if "wanderer" in sources:
                notices.append("Private mapped connections have unconfirmed lifetime and mass. Scout before travel.")
        else:
            if "bridge" in sources:
                lines.append("Verify Ansiblex direction, availability, access and mass.")
            if sources & {"scout", "wanderer"}:
                lines.append(f"Scout first · Verify WH lifetime, mass and size ({ship_size}).")
    lines.extend(notices if full_route else dict.fromkeys(notices))
    if full_route:
        lines.append("Zarzakh excluded. Ship categories are approximate; scout wormholes and check mass.")
    text = "\n".join(lines)
    if include_motd and combined is not None:
        motd, plain = route_export(start[0], end[0], combined, names, now=now,
                                   ship_size=ship_size, notices=notices, full_route=full_route)
        return RouteOutput(text, motd, plain)
    return text
