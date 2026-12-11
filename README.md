# RouteFinder

Alliance Auth route planning using stargates, EVE Scout and authorized Wanderer intelligence.

## Development status

Testable routing core, not yet a deployable Alliance Auth extension. Python 3.12; no runtime dependencies. Directed edges must be normalized by providers. All traversals have equal cost; breadth-first search minimizes jumps.

Run tests from the repository root:

    python -m unittest discover -s tests -v

Private edges are denied unless their map ID is explicitly authorized by a trusted caller. This is not an authentication system. Do not pass map IDs directly from untrusted Discord input.

Unknown or expired wormhole lifetime and unknown or insufficient ship-size limits are excluded. Zarzakh is excluded. Mass, freshness, EOL, gate travel restrictions, live provider adapters and AuthBot integration are not implemented yet. Do not use this core alone for operational fleet routing.

## Next milestone

Verify installed SDE models, Wanderer API response schema and map authorization, then implement live providers and an ephemeral AuthBot route command.
