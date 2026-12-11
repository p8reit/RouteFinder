"""Discover authorized maps; standalone configuration is only used without aa-wanderer."""
import json
from pathlib import Path


def standalone_path():
    from django.conf import settings
    return Path(getattr(settings, "ROUTEFINDER_MAP_FILE",
                        Path.home() / ".config/routefinder/maps.json"))


def standalone_maps():
    from django.conf import settings
    path = standalone_path()
    if path.exists():
        return json.loads(path.read_text())
    return getattr(settings, "ROUTEFINDER_MAPS", [])


def native_configs(maps, user):
    return [
        {"base_url": m.wanderer_url, "slug": m.map_slug, "token": m.map_api_key}
        for m in maps
        if m.accessible_by(user) and m.user_has_account(user)
    ]


def authorized_configs(user):
    from django.apps import apps
    if apps.is_installed("wanderer"):
        model = apps.get_model("wanderer", "WandererManagedMap")
        return native_configs(model.objects.all(), user)
    groups = set(user.groups.values_list("id", flat=True))
    return [c for c in standalone_maps() if groups.intersection(c["group_ids"])]
