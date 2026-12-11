"""Shared staging catalog and ranked routes; no private route cache."""
import json
from pathlib import Path
from datetime import datetime, timezone

from .engine import find_route
from .service import _snapshot

MAX_TARGETS = 100


def catalog_path():
    from django.conf import settings
    return Path(getattr(settings, "ROUTEFINDER_STAGING_FILE",
                        Path.home() / ".config/routefinder/staging.json"))


def validate_catalog(records, resolve):
    if not isinstance(records, list) or len(records) > MAX_TARGETS:
        raise ValueError("Expected a JSON array of at most 100 staging records")
    result = {}
    for record in records:
        if not isinstance(record, dict) or set(record) != {"system", "label"}:
            raise ValueError("Each record needs system and label")
        system, label = record["system"], record["label"]
        if not isinstance(system, str) or not isinstance(label, str):
            raise ValueError("System and label must be strings")
        label = label.strip()
        if not label or len(label) > 60 or any(ord(c) < 32 for c in label):
            raise ValueError("Label must be 1–60 printable characters")
        canonical = resolve(system.strip())
        if not canonical:
            raise ValueError("Unknown or ambiguous solar system: " + system[:100])
        result[canonical.casefold()] = {"system": canonical, "label": label}
    return list(result.values())


def read_catalog():
    path = catalog_path()
    return json.loads(path.read_text()) if path.exists() else []


def rank_paths(edges, origin, targets, *, now, ship_size, allowed_maps, use_bridges):
    rows = []
    for system_id, system, label in targets:
        path = find_route(edges, origin, system_id, now=now, ship_size=ship_size,
                          allowed_maps=allowed_maps, allow_mapped_lifetime=True,
                          use_bridges=use_bridges)
        rows.append((system, label, None if path is None else len(path),
                     0 if path is None else sum(e.source == "gate" for e in path),
                     0 if path is None else sum(e.source == "bridge" for e in path),
                     0 if path is None else sum(e.source in ("scout", "wanderer") for e in path)))
    return sorted(rows, key=lambda row: (row[2] is None, row[2] or 0, row[0].casefold()))


def staging_routes(discord_id, guild_id, origin, ship_size, use_bridges=True):
    from django.db import close_old_connections
    from eve_sde.models import SolarSystem

    close_old_connections()
    try:
        snapshot = _snapshot(discord_id, guild_id, origin, ship_size)
        if isinstance(snapshot, str):
            return snapshot
        start, gates, edges, allowed, notices = snapshot
        records = read_catalog()
        if not records:
            return "No staging systems configured. Ask an Auth administrator to run routefinder_staging."
        systems = dict(SolarSystem.objects.filter(name__in=[r["system"] for r in records]).values_list("name", "id"))
        targets = [(systems[r["system"]], r["system"], r["label"]) for r in records if r["system"] in systems]
        rows = rank_paths(edges, start[0], targets, now=datetime.now(timezone.utc),
                          ship_size=ship_size, allowed_maps=allowed, use_bridges=use_bridges)
        if len(targets) != len(records):
            notices.append("Some configured systems are missing from the SDE.")
        return start[1], rows, notices
    finally:
        close_old_connections()


def staging_detail(discord_id, guild_id, origin, destination, ship_size, use_bridges, *, include_motd=False):
    from .service import calculate
    if not any(r["system"] == destination for r in read_catalog()):
        return "This staging system has been removed. Run the staging command again."
    options = {"include_motd": True} if include_motd else {}
    return calculate(discord_id, guild_id, origin, destination, ship_size, use_bridges=use_bridges, **options)
