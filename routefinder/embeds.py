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
        embed.add_field(name=name, value=value, inline=inline)
    if footer:
        embed.set_footer(text=footer)
    return embed


def scout_embed(hub, destination, origin, size, signature, gates, combined, now):
    baseline = "No gate-only route" if gates is None else f"{gates} jumps via stargates"
    return notification(
        f"New signature from {hub} detected in {destination}",
        fields=(
            (f"Distance from {origin}", f"**{combined} jumps** (gates + Ansiblex)\n{baseline}", False),
            ("Wormhole size", SIZES.get(size, size), True),
            ("Hub signature", signature, True),
        ),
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
    return notification(title.replace("**", ""), "\n".join(details)[:4096] or None,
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
