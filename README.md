# RouteFinder

Alliance Auth and AuthBot route planning using SDE stargates, EVE Scout and authorized Wanderer connections. The shortest path counts each traversal as one jump. Zarzakh is excluded. Verify ship limits, bridge access and wormhole lifetime and mass before travel.

## Upgrading to role-based access

**Before restarting AuthBot**, set the existing Alliance Auth group name in `myauth/settings/local.py`. Use your actual group name in place of this example.

```python
ROUTEFINDER_COMMAND_GROUP = "Command"
```

Members must have an active, linked Alliance Auth account with `discord.access_discord` in the configured Discord guild. Only explicit members of the configured Auth group can view stats and manage RouteFinder grants. They can also route. Discord administrators and AuthBot admins have no implicit override. Missing or blank configuration disables all commands. Start with a populated group.

Install the updated package in the Auth environment. With `routefinder` in `INSTALLED_APPS`, run these commands from the Auth project as the Auth service user.

```sh
python manage.py check
python manage.py migrate routefinder
```

Restart AuthBot and sync slash commands. Grant access to each existing Discord role that needs routing. Ordinary users lose previous routing access until granted. These grants only affect RouteFinder. They do not assign Discord roles, change channel permissions or grant any private map access.

| Command | Effect |
| --- | --- |
| `/routefinder access action:grant role:@Pilots` | Allow route, brothel, staging and staging selections |
| `/routefinder access action:revoke role:@Pilots` | Remove this grant, leaving other grants intact |
| `/routefinder access action:list` | Show granted Discord roles |
| `/routefinder stats days:30 page:1` | Private ranking by total actions, 20 users per page |

The role option uses the server role picker. The everyone role is excluded. Membership is checked on each invocation, including previously opened staging menus. Command visibility in Discord can differ from authorization.

Usage starts after deployment. Each authorized route invocation, staging search and staging selection counts once, even if the lookup fails. Denials, autocomplete, reports, role management and attached exports add no separate counts. Reports include today and up to 364 preceding UTC days. Daily counts persist until removed from the database. RouteFinder stores guild ID, Discord user ID, UTC date, action type and count. It records no routes, destinations, signatures or user names in these counters.

## Home wormhole

Set `ROUTEFINDER_HOME` to an exact SDE system name in Alliance Auth settings.
`/routefinder brothel origin:Jita` accepts an autocomplete origin and optional ship size.
It uses the pilot's private route permissions, enables Ansiblex and counts as a route.

To authorize automatic publication, set `ROUTEFINDER_HOME_ALERTS` to a dictionary
with `channel_id`, `base_url` and `slug` for one Alliance Auth managed Wanderer map.
Everyone who can read that Discord channel can see the published signatures.
The bot checks the configured guild and exact map. Omit the dictionary to disable monitoring.

Optional keys are `ship_size` (default `xlarge`) and `origins` (1–25 canonical SDE
names, default C-N4OD, Jita, Amarr, Dodixie, Rens and Hek). Thera and Turnur
are tracked separately with a required EVE Scout wormhole as their first jump.
G means gates. SCAN means the outgoing signature is unknown.

AuthBot polls every two minutes. It posts the first available route and subsequent
changes to the watched origins’ selected paths, signatures or size limits.
One alert summarizes simultaneous changes. Unrelated map edits and provider
timestamps do not trigger alerts. The last route disappearing triggers a single
closure notice. Failed fetches or sends are retried next poll. Django's cache
holds route fingerprints and a short polling lock. Clearing it can repeat the
initial post. For shared deduplication across restarts use a persistent cache.

Command members who can view the configured home alert channel may use
`/routefinder home_status publish:False full_route:False` for a fresh private
status preview. Set publish to True to send to the configured channel.
Set full_route to True for additional route detail embeds. The command does
not read or modify notification cache state, even when no routes exist.

## Wanderer connection lifetime

The current authorized Wanderer map is authoritative for mapped connection presence.
RouteFinder does not calculate a local age cutoff from insertion or update timestamps.
A connection disappears from routing on a fresh successful fetch when Wanderer removes
it, marks it deleted, or it fails the existing mass, life-status, ship-size or data
validation rules. The old standalone max_age_hours option no longer applies.
EVE Scout expiration is unchanged. Map presence is not proof of live traversability;
scout before travel.

## Development

Python 3.12. The standalone tests use Django and Pycord with in-memory SQLite, a mocked AuthBot identity and no live Discord connection.

```sh
python -m pip install "Django>=5.2,<5.3" "py-cord>=2.6,<3"
python -m unittest discover -s tests -v
```

Keep provider normalization separate from routing. Only trusted callers may supply authorized map IDs. Discord role grants never replace the per-user provider checks.
