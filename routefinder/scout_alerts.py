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


def signature_key(key, edge):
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
    current = {signature_key(key, edge) for key, edge in candidates.items()}
    alerts = []
    if previous is not None:
        for key, edge in sorted(candidates.items()):
            identity = signature_key(key, edge)
            if identity in previous:
                continue
            gates, combined = distances(edges, origin, edge.destination,
                                        now=now, allowed_maps=allowed_maps)
            if combined is not None and combined <= max_jumps:
                alerts.append((identity, key, edge, gates, combined))
    return current, alerts
