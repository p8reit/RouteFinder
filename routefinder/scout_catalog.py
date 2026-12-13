"""List active public Scout connections and rank entrances by directed gate distance."""
from collections import defaultdict, deque
from datetime import datetime, timezone

from .engine import ZARZAKH
from .evescout import load_holes
from .sde import load_gates

PAGE_SIZE = 10
SIZES = {"small": "S", "medium": "M", "large": "L", "xlarge": "XL", "capital": "Capital", "unknown": "Size unknown"}


def gate_distances(gates, origin_id):
    """Compute gate-only distances from one origin with one breadth-first traversal."""
    if origin_id == ZARZAKH:
        return {}
    neighbors = defaultdict(list)
    for edge in gates:
        if edge.source == "gate" and ZARZAKH not in (edge.origin, edge.destination):
            neighbors[edge.origin].append(edge.destination)
    distances = {origin_id: 0}
    queue = deque([origin_id])
    while queue:
        system = queue.popleft()
        for destination in neighbors[system]:
            if destination not in distances:
                distances[destination] = distances[system] + 1
                queue.append(destination)
    return distances


def render_holes(holes, *, now, origin=None, distances=None, hub=None, page=1):
    rows = [hole for hole in holes if hole.expires_at > now and (not hub or hole.hub_name == hub)]
    if not rows:
        return f"No active {hub or 'EVE Scout'} wormholes."
    if distances is None:
        rows.sort(key=lambda h: (h.hub_name, h.system_name, h.signature))
    else:
        rows.sort(key=lambda h: (distances.get(h.system_id, float("inf")), h.system_name,
                                 h.hub_name, h.signature))
    pages = (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE
    if not 1 <= page <= pages:
        return f"Choose a page from 1 to {pages}."
    heading = f"**{len(rows)} active {hub or 'Scout'} holes**"
    if origin:
        heading += f" · gates from {origin}"
    lines = [f"{heading} · page {page}/{pages}"]
    for hole in rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]:
        expiry = hole.expires_at.astimezone(timezone.utc).strftime("%d %b %H:%M")
        distance = ""
        if distances is not None:
            jumps = distances.get(hole.system_id)
            distance = ("No gate route" if jumps is None else f"{jumps} {'gate' if jumps == 1 else 'gates'}") + " · "
        lines.append(f"{distance}{hole.system_name} `{hole.signature}` → {hole.hub_name} "
                     f"`{hole.hub_signature}` · {SIZES[hole.max_ship_size]} · expires {expiry} EVE")
    return "\n".join(lines)


def list_holes(origin=None, hub=None, page=1):
    from django.db import close_old_connections
    from eve_sde.models import SolarSystem

    close_old_connections()
    try:
        distances = None
        if origin is not None:
            match = SolarSystem.objects.filter(name__iexact=origin.strip()).values_list("id", "name").first()
            if match is None:
                return "Unknown origin. Select an EVE solar system."
            origin_id, origin = match
            distances = gate_distances(load_gates(), origin_id)
        holes = load_holes(now=datetime.now(timezone.utc))
        return render_holes(holes, now=datetime.now(timezone.utc), origin=origin, distances=distances,
                            hub=hub, page=page)
    finally:
        close_old_connections()
