"""Guild-scoped RouteFinder policy and authorized command counts."""
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.db import close_old_connections
from django.db.models import F, Q, Sum

from .models import DailyUsage, RouteRole

DENIED = "You do not have access to this RouteFinder command."
ACTIONS = ("route", "staging", "selection")


def report(guild_id, days, page):
    if not 1 <= days <= 365 or page < 1:
        return "Choose 1–365 days and a positive page number."
    today = datetime.now(timezone.utc).date()
    first = today - timedelta(days=days - 1)
    usage = DailyUsage.objects.filter(guild_id=guild_id, day__range=(first, today))
    rows = usage.values("discord_id").annotate(
        total=Sum("count"),
        **{key: Sum("count", filter=Q(command=key), default=0) for key in ACTIONS},
    ).order_by("-total", "discord_id")
    users = rows.count()
    if not users:
        return "No RouteFinder usage in this period."
    pages = (users + 19) // 20
    if page > pages:
        return f"Choose a page from 1 to {pages}."
    total = usage.aggregate(total=Sum("count"))["total"]
    lines = [f"**RouteFinder · {first} to {today} UTC**",
             f"Users: {users} · Actions: {total} · Page {page}/{pages}",
             "User · Route / Staging / Selections · Total"]
    for row in rows[(page-1)*20:page*20]:
        lines.append(f"<@{row['discord_id']}> · {row['route']} / {row['staging']} / "
                     f"{row['selection']} · **{row['total']}**")
    return "\n".join(lines)


def authorize(guild_id, discord_id, role_ids, action, *, role_id=None, days=30, page=1):
    """Return None for an allowed navigation action, otherwise a private reply."""
    from aadiscordbot.utils.auth import get_auth_user
    from aadiscordbot.cogs.utils.exceptions import NotAuthenticated

    group = getattr(settings, "ROUTEFINDER_COMMAND_GROUP", "")
    if not isinstance(group, str) or not group.strip() or guild_id != int(settings.DISCORD_GUILD_ID):
        return DENIED
    close_old_connections()
    try:
        try:
            user = get_auth_user(discord_id, guild=guild_id)
        except NotAuthenticated:
            return DENIED
        if not user.is_active or not user.has_perm("discord.access_discord"):
            return DENIED
        command = user.groups.filter(name=group).exists()
        roles = RouteRole.objects.filter(guild_id=guild_id)
        if action in ACTIONS:
            if not command and not roles.filter(role_id__in=role_ids).exists():
                return DENIED
            bucket, created = DailyUsage.objects.get_or_create(
                guild_id=guild_id, discord_id=discord_id, command=action,
                day=datetime.now(timezone.utc).date(), defaults={"count": 1})
            if not created:
                DailyUsage.objects.filter(pk=bucket.pk).update(count=F("count") + 1)
            return None
        if not command:
            return DENIED
        if action in ("replay_scout", "home_status"):
            return None
        if action == "stats":
            return report(guild_id, days, page)
        if action == "list":
            ids = roles.order_by("role_id").values_list("role_id", flat=True)
            return "RouteFinder roles (in addition to Command):\n" + (
                "\n".join(f"<@&{rid}>" for rid in ids) or "None")
        if not role_id or role_id == guild_id:
            return "Select a server role other than @everyone."
        if action == "grant":
            RouteRole.objects.get_or_create(guild_id=guild_id, role_id=role_id)
            return f"<@&{role_id}> can use RouteFinder route, brothel and staging."
        if action == "revoke":
            roles.filter(role_id=role_id).delete()
            return f"Removed the RouteFinder grant for <@&{role_id}>."
        return DENIED
    finally:
        close_old_connections()
