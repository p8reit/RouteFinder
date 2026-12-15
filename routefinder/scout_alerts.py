"""Route-aware public signature alerts; no aa-evescout dependency."""
from .engine import find_route


def signature_candidates(edges, hubs):
    """One record per hub-side signature; expiry is identity-independent."""
    return {
        (hubs[e.origin], e.destination, e.signature): e
        for e in edges
        if e.source == "scout" and e.origin in hubs
        and e.destination not in hubs and e.signature
    }


def signature_key(key):
    # Rolling expiry corrections must not generate another notification.
    return ":".join(map(str, key))


def distances(edges, origin, destination, *, now, allowed_maps):
    """Approach the entrance without traversing any wormhole."""
    travel = [e for e in edges if e.source in ("gate", "bridge")]
    gates = find_route(travel, origin, destination, now=now, gates_only=True)
    combined = find_route(travel, origin, destination, now=now,
                          allowed_maps=allowed_maps, use_bridges=True)
    return (None if gates is None else len(gates),
            None if combined is None else len(combined))


def new_alerts(candidates, previous, edges, origin, *, now, allowed_maps, max_jumps):
    """Return current identities and eligible unseen alerts; None seeds silently."""
    current = {signature_key(key) for key in candidates}
    alerts = []
    if previous is not None:
        for key, edge in sorted(candidates.items()):
            identity = signature_key(key)
            if identity in previous:
                continue
            gates, combined = distances(edges, origin, edge.destination,
                                        now=now, allowed_maps=allowed_maps)
            if combined is not None and combined <= max_jumps:
                alerts.append((identity, key, edge, gates, combined))
    return current, alerts


def alert_rules(config):
    """Normalize legacy and multi-origin settings without changing cache keys."""
    raw = config.get("rules", [config])
    if not isinstance(raw, list) or not 1 <= len(raw) <= 20:
        raise ValueError("Configure between 1 and 20 Scout alert rules")
    rules = []
    seen = set()
    for rule in raw:
        origin = rule["origin"].strip()
        channel_id = int(rule["channel_id"])
        max_jumps = int(rule.get("max_jumps", 15))
        identity = (channel_id, origin.casefold())
        if not origin or channel_id <= 0 or max_jumps < 0 or identity in seen:
            raise ValueError("Invalid or duplicate Scout alert rule")
        seen.add(identity)
        rules.append(dict(origin=origin, channel_id=channel_id, max_jumps=max_jumps))
    return rules


def grouped_alerts(rules, candidates, edges, origins, previous, *, now, allowed_maps):
    """Plan per-rule cache updates and group unseen eligible alerts per channel."""
    states, groups = {}, {}
    for rule in rules:
        channel_id, origin = rule["channel_id"], rule["origin"]
        key = (channel_id, origin)
        origin_id, origin_name = origins[origin]
        current, alerts = new_alerts(candidates, previous[key], edges, origin_id,
                                    now=now, allowed_maps=allowed_maps,
                                    max_jumps=rule["max_jumps"])
        pending = {identity for identity, *_ in alerts}
        states[key] = current - pending
        for identity, candidate, edge, gates, combined in alerts:
            group = groups.setdefault((channel_id, identity), (candidate, edge, []))
            group[2].append((key, origin_name, gates, combined))
    return states, groups
