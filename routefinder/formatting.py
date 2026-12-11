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

    lines = [f"Start: **{start}**"]
    if full_route:
        for index, edge in enumerate(path, 1):
            step = f"Gate to {name(edge.destination)}" if edge.source == "gate" else transition(edge)
            lines.append(f"{index}. {step}")
    else:
        gates = 0
        last = None
        for edge in path:
            if edge.source == "gate":
                gates += 1
                last = edge.destination
                continue
            if gates:
                lines.append(f"Travel to **{name(last)}** ({gates} gate {'jump' if gates == 1 else 'jumps'})")
                gates = 0
            lines.append(transition(edge))
        if gates:
            lines.append(f"Travel to **{name(last)}** ({gates} gate {'jump' if gates == 1 else 'jumps'})")
    lines.append("Destination reached." if path else "Already at destination.")
    return lines
