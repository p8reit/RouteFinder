"""Public SDE solar system autocomplete."""
from functools import lru_cache


def matching_names(names, query):
    query = query.strip().casefold()
    matches = {name for name in names if query in name.casefold()}
    return sorted(matches, key=lambda name: (
        name.casefold() != query,
        not name.casefold().startswith(query),
        name.casefold(),
        name,
    ))[:25]


@lru_cache(maxsize=1)
def system_catalog():
    from django.db import close_old_connections
    from eve_sde.models import SolarSystem

    close_old_connections()
    try:
        names = tuple(SolarSystem.objects.values_list("name", flat=True))
        if not names:
            raise RuntimeError("Solar system catalog is empty")
        return names
    finally:
        close_old_connections()


def search_systems(query):
    return matching_names(system_catalog(), query)
