"""Wanderer map API adapter. Only fetch maps authorized by the caller."""
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from urllib.parse import urlsplit
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from uuid import UUID

from .engine import Edge

# Wanderer connection.ts and thera_data_fetcher.ex, revision
# 94983d2042d2d7d52d0b340099e0efda3441ba42.
# Conservative mapping: medium/large Scout holes share Wanderer code 1.
SIZE = {0: "small", 1: "medium", 2: "xlarge", 3: "xlarge", 4: "capital"}
LONG_LIFE = {4, 5, 6}
MAX_AGE = timedelta(hours=12)
SIG = re.compile(r"[A-Z]{3}-[0-9]{3}")


def timestamp(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("Timezone required")
    return result


def connection_edges(connections, signatures, *, map_id, now, max_age=MAX_AGE):
    """Return eligible directed edges and rejection counts, not actual expiry estimates."""
    if not isinstance(max_age, timedelta) or not timedelta(0) < max_age <= timedelta(hours=12):
        raise ValueError("Map age limit must be positive and at most 12 hours")
    if not map_id:
        raise ValueError("Map ID required")
    if not isinstance(connections, list) or not isinstance(signatures, list):
        raise ValueError("Unexpected Wanderer response")
    linked = defaultdict(set)
    for sig in signatures:
        if not isinstance(sig, dict):
            continue
        if sig.get("deleted") is not False or sig.get("group") != "Wormhole":
            continue
        a, b, name = sig.get("solar_system_id"), sig.get("linked_system_id"), sig.get("eve_id")
        if type(a) is int and type(b) is int and isinstance(name, str) and SIG.fullmatch(name):
            linked[a, b].add(name)

    edges, skipped = [], Counter()
    pairs = Counter(tuple(sorted((c["solar_system_source"], c["solar_system_target"])))
                    for c in connections if isinstance(c, dict)
                    and c.get("type") == 0
                    and type(c.get("solar_system_source")) is int
                    and type(c.get("solar_system_target")) is int)
    for c in connections:
        try:
            if c["map_id"] != map_id:
                skipped["map_mismatch"] += 1
                continue
            if c["type"] == 2:
                a, b = c["solar_system_source"], c["solar_system_target"]
                if type(a) is not int or type(b) is not int or min(a, b) <= 0 or a == b:
                    raise ValueError("Invalid bridge systems")
                # Map links describe a pair, not confirmed live structure access.
                # Retain both directions as candidates; pilots must verify transit.
                for origin, destination in ((a, b), (b, a)):
                    edge = Edge(origin, destination, "bridge", map_id, "xlarge")
                    if edge not in edges:
                        edges.append(edge)
                continue
            if c["type"] != 0:
                skipped["not_wormhole"] += 1
                continue
            if c["mass_status"] != 0 or c["time_status"] not in LONG_LIFE:
                skipped["mass_or_lifetime"] += 1
                continue
            size = SIZE[c["ship_size_type"]]
            created, updated = timestamp(c["inserted_at"]), timestamp(c["updated_at"])
            cutoff = created + min(max_age, timedelta(hours={4: 16, 5: 24, 6: 48}[c['time_status']]))
            if not created <= updated <= now < cutoff:
                skipped["stale_or_future"] += 1
                continue
            a, b = c["solar_system_source"], c["solar_system_target"]
            if type(a) is not int or type(b) is not int or min(a,b) <= 0 or a == b:
                raise ValueError("Invalid systems")
            if pairs[tuple(sorted((a,b)))] != 1:
                skipped["ambiguous_connection"] += 1
                continue
            for origin, destination in ((a,b), (b,a)):
                names = linked[origin,destination]
                signature = next(iter(names)) if len(names) == 1 else None
                edges.append(Edge(origin, destination, "wanderer", map_id, size,
                                  signature=signature, usable_until=cutoff))
        except (KeyError, ValueError, TypeError, AttributeError):
            skipped["invalid_record"] += 1
    return edges, skipped


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def load_connections(base_url, map_id, token, *, now, max_age=MAX_AGE):
    """HTTPS only; no credential forwarding across redirects."""
    parts = urlsplit(base_url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment or parts.path not in ("", "/"):
        raise ValueError("Expected HTTPS Wanderer origin")
    map_id = str(UUID(map_id))
    opener = build_opener(NoRedirect())
    def fetch(resource):
        request = Request(base_url.rstrip("/") + f"/api/maps/{map_id}/{resource}",
                          headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        with opener.open(request, timeout=15) as response:
            return json.load(response)["data"]
    return connection_edges(fetch("connections"), fetch("signatures"), map_id=map_id, now=now, max_age=max_age)


def resolve_map_id(base_url, slug, token):
    """Resolve a managed map slug to its API UUID without following redirects."""
    from urllib.parse import quote

    parts = urlsplit(base_url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment or parts.path not in ("", "/"):
        raise ValueError("Expected HTTPS Wanderer origin")
    request = Request(base_url.rstrip("/") + "/api/v1/maps/" + quote(slug, safe=""),
                      headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    with build_opener(NoRedirect()).open(request, timeout=15) as response:
        data = json.load(response)["data"]
    return str(UUID(data["id"]))
