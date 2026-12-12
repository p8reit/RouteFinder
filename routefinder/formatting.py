"""Render navigation instructions without changing route selection."""


def route_lines(start, path, names, *, full_route=False):
    def name(system):
        return names.get(system, str(system))

    def transition(edge):
        origin, destination = name(edge.origin), name(edge.destination)
        if edge.source == "bridge":
            return f"Ansiblex: **{origin} → {destination}** [Wanderer; verify access]"
        signature = edge.signature
        if origin in ("Thera", "Turnur"):
            action = f"Exit {origin} to **{destination}**"
        elif destination in ("Thera", "Turnur"):
            action = f"Enter {destination} from **{origin}**"
        else:
            action = f"Wormhole: **{origin} → {destination}**"
        source = "EVE Scout" if edge.source == "scout" else "Wanderer"
        detail = f"using `{signature}`" if signature else "— signature unconfirmed; scan required"
        return f"{action} {detail} [{source}]"

    if not full_route:
        if not path:
            return [f"**{start}** · Already at destination."]
        total = len(path)
        title = f"**{start} → {name(path[-1].destination)}** · {total}"
        if all(e.source == "gate" for e in path):
            return [f"{title} gate {'jump' if total == 1 else 'jumps'}"]

        lines = [f"{title} {'jump' if total == 1 else 'jumps'}"]
        gates = 0
        for edge in path:
            if edge.source == "gate":
                gates += 1
                continue
            if gates:
                lines.append(f"{gates} {'gate' if gates == 1 else 'gates'} → **{name(edge.origin)}**")
                gates = 0
            if edge.source == "bridge":
                label = "Ansiblex"
            else:
                sig = f"`{edge.signature}`" if edge.signature else "scan required"
                label = f"WH {sig}"
            lines.append(f"{label} → **{name(edge.destination)}**")
        if gates:
            lines.append(f"{gates} {'gate' if gates == 1 else 'gates'} → **{name(path[-1].destination)}**")
        return lines

    lines = [f"Start: **{start}**"]
    for index, edge in enumerate(path, 1):
        step = f"Gate to {name(edge.destination)}" if edge.source == "gate" else transition(edge)
        lines.append(f"{index}. {step}")
    lines.append("Destination reached." if path else "Already at destination.")
    return lines
