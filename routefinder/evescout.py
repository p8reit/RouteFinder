"""Active EVE Scout wormholes and the directed edges used by routing."""
import json
from dataclasses import dataclass
from datetime import datetime
from threading import Lock
from time import monotonic
from urllib.request import Request, urlopen

from .engine import Edge, SIZES

URL = "https://api.eve-scout.com/v2/public/signatures"
CACHE_SECONDS = 60
_feed_lock = Lock()
_feed = ()
_refresh_at = 0.0


@dataclass(frozen=True)
class ScoutHole:
    hub_name: str
    hub_id: int
    hub_signature: str
    system_name: str
    system_id: int
    signature: str
    max_ship_size: str
    expires_at: datetime
    id: str = ""


def _holes(records):
    for record in records:
        try:
            if (record.get("completed") is not True
                    or record.get("signature_type") != "wormhole"
                    or record.get("out_system_name") not in ("Thera", "Turnur")):
                continue
            size = record["max_ship_size"]
            expires = datetime.fromisoformat(record["expires_at"])
            if expires.tzinfo is None:
                continue
            hub_id, system_id = int(record["out_system_id"]), int(record["in_system_id"])
            if min(hub_id, system_id) <= 0 or hub_id == system_id:
                continue
            hub_sig, entrance_sig = record["out_signature"], record["in_signature"]
            if not all(isinstance(s, str) and s.strip() for s in (hub_sig, entrance_sig)):
                continue
            system = record.get("in_system_name")
            yield ScoutHole(record["out_system_name"], hub_id, hub_sig.strip(),
                            system.strip() if isinstance(system, str) and system.strip() else str(system_id),
                            system_id, entrance_sig.strip(), size if size in SIZES else "unknown", expires,
                            str(record.get("id") or ""))
        except (KeyError, ValueError, TypeError, AttributeError):
            continue


def _edges(holes):
    edges = []
    for hole in holes:
        if hole.max_ship_size not in SIZES:
            continue
        edges.extend([
            Edge(hole.hub_id, hole.system_id, "scout", max_size=hole.max_ship_size,
                 expires_at=hole.expires_at, signature=hole.hub_signature),
            Edge(hole.system_id, hole.hub_id, "scout", max_size=hole.max_ship_size,
                 expires_at=hole.expires_at, signature=hole.signature),
        ])
    return edges


def signature_edges(records, *, now):
    return _edges(hole for hole in _holes(records) if hole.expires_at > now)


def load_holes(*, now):
    """Share successful HTTP snapshots within AuthBot, filtering expiry on every read."""
    global _feed, _refresh_at
    with _feed_lock:
        if monotonic() >= _refresh_at:
            request = Request(URL, headers={"User-Agent": "RouteFinder/0.1", "Accept": "application/json"})
            with urlopen(request, timeout=15) as response:
                records = json.load(response)
            if not isinstance(records, list):
                raise ValueError("Unexpected EVE Scout response")
            _feed = tuple(_holes(records))
            _refresh_at = monotonic() + CACHE_SECONDS
        return [hole for hole in _feed if hole.expires_at > now]


def load_signatures(*, now):
    return _edges(load_holes(now=now))
