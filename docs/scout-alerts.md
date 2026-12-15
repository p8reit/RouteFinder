# EVE Scout alerts (opt-in)

RouteFinder can publish new Thera and Turnur signatures through the existing AuthBot. No aa-evescout modification is required. Only completed, unexpired public signatures are considered. The distance to the known-space entrance uses gates and explicitly authorized mapped Ansiblex links, never wormholes. The threshold applies to that distance.

In Alliance Auth local settings, configure (replace the channel ID and use the exact managed map URL and slug):

    ROUTEFINDER_SCOUT_ALERTS = {
        "channel_id": 123456789012345678,
        "origin": "C-N4OD",
        "max_jumps": 15,
        "maps": [
            {"base_url": "https://wanderer.example.org", "slug": "example-map"},
        ],
    }

Only include maps whose bridge intelligence is approved for every reader of the channel. Use a private guild channel; verify all role/member overrides. This is an explicit administrator publication grant, not per-user route authorization. Mapped bridges do not guarantee live access or availability. Tokens are read from the existing managed map records. No token belongs in settings.

The monitor polls every five minutes, silently seeds existing signatures on first successful poll, and suppresses repeats using the configured Django cache. Use a shared persistent cache (Redis with persistence if restart durability is required). Cache eviction/loss causes a fresh silent seed. A map/API failure aborts the poll without advancing state; it retries next interval. Signatures outside the configured distance at first observation are not later announced merely because routing changes. Discord delivery and cache updates are not atomic; a crash between them can replay a message.

Test before enabling:

    python -m unittest discover -s tests -v

Restart AuthBot after configuring. Confirm the first poll is quiet, check logs, verify a new live signature and compare with the in-game Ansiblex route. Disable overlapping upstream notifications only after confirming delivery. Remove ROUTEFINDER_SCOUT_ALERTS and restart to roll back alerts; the original EVE Scout module is untouched.


## Multiple staging rules

The legacy single-origin settings remain supported. Alternatively, use up to 20 unique channel/origin pairs and share the managed maps:

    ROUTEFINDER_SCOUT_ALERTS = {
        "rules": [
            {"origin": "C-N4OD", "channel_id": 123456789012345678, "max_jumps": 15},
            {"origin": "Alsavoinon", "channel_id": 123456789012345678, "max_jumps": 15},
        ],
        "maps": [
            {"base_url": "https://wanderer.example.org", "slug": "example-map"},
        ],
    }

Replace example IDs and map details. Each rule has its own threshold and cache key. Keep existing origin spelling and channel ID unchanged to retain notification history. New rules silently seed existing signatures. Rules that qualify for a new signature in the same channel share one embed; different channels get separate messages. Every destination channel must be authorized to receive intelligence derived from all configured maps. Invalid or public channels are skipped and logged.

The shared poll fetches Scout and Wanderer data once. Existing single-origin diagnostic callers can continue using snapshot(config); multi-origin diagnostics use shared_snapshot(config, alert_rules(config)). Successful polls log active signature, rule, queued channel alert and delivery counts.


## Manual replay

Command-group members can run `/routefinder replay_scout hours:1 hub:Both publish:False`.
The default is a private preview; set publish to True to send labeled replay embeds
to configured private channels the caller can view. Hours range from 1 to 24.
Only currently active, completed signatures with a valid timezone-aware created_at
inside the requested window are included. updated_at and completed_at are not used
as discovery times. Invalid or absent creation times are reported and skipped.
Existing origin thresholds and per-channel grouping apply. More than 50 matching
channel alerts requires a shorter window. Replay never changes automatic notification
history, so repeated explicit publishes may repeat messages. Removed signatures cannot
be recovered from the current public endpoint.
