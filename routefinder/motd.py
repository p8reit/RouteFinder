"""Export the exact calculated route to EVE fleet MOTD source and plain text."""
from dataclasses import dataclass
from datetime import timezone
from html import escape


@dataclass(frozen=True)
class RouteOutput:
    text: str
    motd: str
    plain: str


def route_export(start, end, path, names, *, now, ship_size, notices, full_route=False):
    def render(linked):
        def text(value):
            return escape(value, quote=False) if linked else value

        def system(system_id):
            name = text(names.get(system_id, str(system_id)))
            return f'<a href="showinfo:5//{system_id}">{name}</a>' if linked else name

        title = f"RouteFinder: {system(start)} → {system(end)}"
        if linked:
            title = f"<b>{title}</b>"
        gates = sum(e.source == "gate" for e in path)
        bridges = sum(e.source == "bridge" for e in path)
        lines = [title,
                 f"{len(path)} jumps | {gates} gates / {bridges} Ansiblex / {len(path)-gates-bridges} wormholes | {text(ship_size)}",
                 now.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M EVE"),
                 f"Start: {system(start)}"]
        count = 0
        last = None
        for edge in path:
            if edge.source == "gate" and not full_route:
                count += 1
                last = edge.destination
                continue
            if count:
                lines.append(f"Travel to {system(last)} ({count} gate jumps)")
                count = 0
            origin, destination = system(edge.origin), system(edge.destination)
            if edge.source == "gate":
                lines.append(f"Gate to {destination}")
            elif edge.source == "bridge":
                lines.append(f"Ansiblex: {origin} → {destination} (verify access)")
            else:
                source = "EVE Scout" if edge.source == "scout" else "Wanderer"
                signature = text(edge.signature) if edge.signature else "unknown; scan required"
                lines.append(f"Wormhole: {origin} → {destination} | {signature} [{source}]")
        if count:
            lines.append(f"Travel to {system(last)} ({count} gate jumps)")
        lines.append("Destination reached." if path else "Already at destination.")
        lines.append("Verify wormhole lifetime, mass, signatures and Ansiblex transit access.")
        lines.extend(text(notice) for notice in notices)
        return ("<br>" if linked else "\n").join(lines)
    return render(True), render(False)
