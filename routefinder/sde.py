"""Read static directed gate connections from Alliance Auth SDE."""

from .engine import Edge


def gate_edges(rows):
    """Normalize (origin system ID, destination system ID) pairs."""
    return [
        Edge(origin, destination)
        for origin, destination in rows
        if origin is not None and destination is not None
    ]


def load_gates():
    from eve_sde.models import Stargate

    rows = Stargate.objects.values_list(
        "solar_system_id", "destination__solar_system_id"
    ).iterator(chunk_size=2000)
    return gate_edges(rows)
