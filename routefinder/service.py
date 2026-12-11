"""Alliance Auth integration. Map access uses explicit local group allowlists."""
from datetime import datetime, timedelta, timezone

from .engine import find_route, SIZES
from .sde import load_gates
from .evescout import load_signatures
from .wanderer import load_connections
from .formatting import route_lines


def permitted_maps(configs, group_ids):
    return [config for config in configs
            if set(config["group_ids"]).intersection(group_ids)]


def calculate(discord_id, guild_id, origin, destination, ship_size, full_route=False):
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
    group_ids = set(account.user.groups.values_list("id", flat=True))
    configs = permitted_maps(getattr(settings, "ROUTEFINDER_MAPS", []), group_ids)

    def resolve(name):
        matches = list(SolarSystem.objects.filter(name__iexact=name.strip()).values_list("id", "name")[:2])
        return matches[0] if len(matches) == 1 else None

    start, end = resolve(origin), resolve(destination)
    if start is None or end is None:
        return "Unknown or ambiguous solar system. Enter its exact name."

    gates = load_gates()
    edges = list(gates)
    notices = []
    try:
        edges.extend(load_signatures(now=datetime.now(timezone.utc)))
    except Exception:
        notices.append("EVE Scout unavailable; results are incomplete.")
    allowed = set()
    for config in configs:
        try:
            private, _ = load_connections(config["base_url"], config["map_id"], config["token"],
                now=datetime.now(timezone.utc),
                max_age=timedelta(hours=config.get("max_age_hours", 4)))
            edges.extend(private)
            allowed.update(e.map_id for e in private)
        except Exception:
            notices.append("An authorized map is unavailable; results are incomplete.")

    # Recheck account and group authorization after network requests.
    account = DiscordUser.objects.select_related("user").filter(uid=discord_id, user__is_active=True).first()
    if account is None or not account.user.has_perm("discord.access_discord"):
        return "Authorization changed. Please try again."
    if not group_ids.issubset(set(account.user.groups.values_list("id", flat=True))):
        return "Authorization changed. Please try again."

    now = datetime.now(timezone.utc)
    options = dict(now=now, ship_size=ship_size)
    baseline = find_route(gates, start[0], end[0], gates_only=True, **options)
    public = find_route(edges, start[0], end[0], **options)
    combined = find_route(edges, start[0], end[0], allowed_maps=allowed,
                          allow_mapped_lifetime=True, **options)
    def length(path):
        return "No route" if path is None else str(len(path)) + " jumps"
    lines = [f"**{start[1]} → {end[1]}** ({ship_size})",
             f"Gates: {length(baseline)} | Public: {length(public)} | Authorized: {length(combined)}"]
    if combined is not None:
        names = dict(SolarSystem.objects.filter(id__in=[e.destination for e in combined]).values_list("id", "name"))
        names[start[0]] = start[1]
        if baseline is not None:
            lines.append(f"Jumps saved: **{len(baseline) - len(combined)}**")
        gate_count = sum(e.source == 'gate' for e in combined)
        lines.append(f"{gate_count} gate jumps · {len(combined) - gate_count} wormhole jumps")
        lines.extend(route_lines(start[1], combined, names, full_route=full_route))
        if any(e.source == "wanderer" for e in combined):
            notices.append("Private mapped connections have unconfirmed expiration. Scout before travel.")
    lines.extend(notices)
    lines.append("Zarzakh excluded. Ship categories are approximate; scout wormholes and check mass.")
    return "\n".join(lines)
