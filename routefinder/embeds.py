"""Shared Discord embed presentation for RouteFinder notifications and replies."""
import discord

COLOUR = 0x3498DB
SIZES = {"small": "Small", "medium": "Medium", "large": "Large",
         "xlarge": "Extra-Large", "capital": "Capital"}


def notification(title, description=None, *, fields=(), footer=None, timestamp=None):
    embed = discord.Embed(title=title, description=description, colour=COLOUR,
                          timestamp=timestamp)
    embed.set_author(name="RouteFinder")
    for name, value, inline in fields:
        for index in range(0, len(value), 1024):
            embed.add_field(name=name if index == 0 else f"{name} (continued)",
                            value=value[index:index + 1024], inline=inline)
    if footer:
        embed.set_footer(text=footer)
    return embed


def scout_embed(hub, destination, origin, size, signature, gates, combined, now):
    return scout_multi_embed(hub, destination, size, signature,
                             [(origin, gates, combined)], now)


def scout_multi_embed(hub, destination, size, signature, distances, now):
    fields = []
    for origin, gates, combined in distances:
        baseline = "No gate-only route" if gates is None else f"{gates} jumps via stargates"
        fields.append((f"Distance from {origin}",
                       f"**{combined} jumps** (gates + Ansiblex)\n{baseline}", False))
    fields.extend((
        ("Wormhole size", SIZES.get(size, size), True),
        ("Hub signature", signature, True),
    ))
    return notification(
        f"New signature from {hub} detected in {destination}",
        fields=fields,
        footer="EVE-Scout • Verify Ansiblex access, wormhole mass and life",
        timestamp=now,
    )


def home_embed(message, *, now):
    """Preserve the existing home event text and move its sections into fields."""
    title, *lines = message.splitlines()
    fields = []
    details = []
    for line in lines:
        if line.startswith("Jumps · "):
            fields.append(("Distances from staging", line.removeprefix("Jumps · "), False))
        elif line.startswith("Scout · "):
            fields.append(("EVE-Scout connections", line.removeprefix("Scout · "), False))
        elif line == "Scout first · Check mass and life":
            continue
        else:
            details.append(line)
    # Discord field values are capped at 1024; descriptions at 4096.
    if len("\n".join(details)) > 3000:
        details = ["Route details exceed embed limits. Use /routefinder brothel for the complete route."]
    return notification(title.replace("**", ""), "\n".join(details) or None,
                        fields=fields,
                        footer="Wanderer • EVE-Scout • Check mass and life",
                        timestamp=now)


def reply_embeds(text, title="RouteFinder"):
    """Keep complete text, splitting at line boundaries where possible."""
    chunk = ""
    for line in text.splitlines(keepends=True):
        while line:
            room = 3900 - len(chunk)
            if len(line) <= room:
                chunk += line
                break
            if chunk:
                yield notification(title, chunk)
                chunk = ""
            else:
                yield notification(title, line[:3900])
                line = line[3900:]
    if chunk:
        yield notification(title, chunk)
