"""Public EVE Scout signature provider."""
import json
from datetime import datetime
from urllib.request import Request, urlopen

from .engine import Edge, SIZES

URL = "https://api.eve-scout.com/v2/public/signatures"


def signature_edges(records, *, now):
    edges = []
    for record in records:
        try:
            if (record.get("completed") is not True
                    or record.get("signature_type") != "wormhole"
                    or record.get("out_system_name") not in ("Thera", "Turnur")):
                continue
            size = record["max_ship_size"]
            expires = datetime.fromisoformat(record["expires_at"])
            if size not in SIZES or expires.tzinfo is None or expires <= now:
                continue
            outer, inner = int(record["out_system_id"]), int(record["in_system_id"])
            out_sig, in_sig = record["out_signature"], record["in_signature"]
            if outer <= 0 or inner <= 0 or outer == inner:
                continue
            if not all(isinstance(s, str) and s.strip() for s in (out_sig, in_sig)):
                continue
            edges.extend([
                Edge(outer, inner, "scout", max_size=size, expires_at=expires, signature=out_sig),
                Edge(inner, outer, "scout", max_size=size, expires_at=expires, signature=in_sig),
            ])
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
    return edges


def load_records():
    request = Request(URL, headers={"User-Agent": "RouteFinder/0.1", "Accept": "application/json"})
    with urlopen(request, timeout=15) as response:
        records = json.load(response)
    if not isinstance(records, list):
        raise ValueError("Unexpected EVE Scout response")
    return records


def load_signatures(*, now):
    return signature_edges(load_records(), now=now)


def recent_signatures(records, *, now, since):
    """Use creation time only; never infer discovery from expiry or updates."""
    eligible = []
    unknown = 0
    for record in records:
        if not signature_edges([record], now=now):
            continue
        try:
            created = datetime.fromisoformat(record['created_at'])
            if created.tzinfo is None or created > now:
                raise ValueError('Invalid creation time')
        except (KeyError, TypeError, ValueError):
            unknown += 1
            continue
        if since <= created <= now:
            eligible.append(record)
    return signature_edges(eligible, now=now), unknown
