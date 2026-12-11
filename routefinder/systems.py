"""Public SDE solar system autocomplete."""


def matching_names(names, query):
    query = query.strip().casefold()
    matches = {name for name in names if query in name.casefold()}
    return sorted(matches, key=lambda name: (
        name.casefold() != query,
        not name.casefold().startswith(query),
        name.casefold(),
        name,
    ))[:25]


def search_systems(query):
    from eve_sde.models import SolarSystem

    names = SolarSystem.objects.filter(
        name__icontains=query.strip()
    ).values_list("name", flat=True)
    return matching_names(names, query)
