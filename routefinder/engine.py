from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime

ZARZAKH = 30100000
SIZES = {'small': 1, 'medium': 2, 'large': 3, 'xlarge': 4, 'capital': 5}

@dataclass(frozen=True)
class Edge:
    origin: int
    destination: int
    source: str = 'gate'
    map_id: str | None = None
    max_size: str | None = None
    expires_at: datetime | None = None
    signature: str | None = None
    usable_until: datetime | None = None


def find_route(edges, origin, destination, *, now, ship_size='xlarge', allowed_maps=(), gates_only=False, allow_mapped_lifetime=False, use_bridges=False):
    """Shortest hop path; private edges require explicit map authorization."""
    size = SIZES[ship_size]
    if ZARZAKH in (origin, destination):
        return None
    graph = defaultdict(list)
    for edge in edges:
        if ZARZAKH in (edge.origin, edge.destination):
            continue
        if edge.source in ('wanderer', 'bridge') and (not edge.map_id or edge.map_id not in allowed_maps):
            continue
        if edge.source not in ('gate', 'scout', 'wanderer', 'bridge'):
            continue
        if edge.source == 'bridge':
            if gates_only or not use_bridges or SIZES.get(edge.max_size, 0) < size:
                continue
        elif edge.source != 'gate':
            if gates_only or SIZES.get(edge.max_size, 0) < size:
                continue
            if edge.expires_at is not None:
                if edge.expires_at <= now:
                    continue
            elif not (edge.source == 'wanderer' and allow_mapped_lifetime
                      and edge.usable_until is not None and edge.usable_until > now):
                continue
            if edge.usable_until is not None and edge.usable_until <= now:
                continue
        graph[edge.origin].append(edge)
    queue = deque([origin])
    previous = {origin: None}
    while queue:
        system = queue.popleft()
        if system == destination:
            path = []
            while previous[system] is not None:
                edge = previous[system]
                path.append(edge)
                system = edge.origin
            return list(reversed(path))
        for edge in graph[system]:
            if edge.destination not in previous:
                previous[edge.destination] = edge
                queue.append(edge.destination)
    return None
