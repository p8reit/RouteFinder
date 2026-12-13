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

## Public EVE Scout holes and proximity alerts

Use `/routefinder holes` for active entrances and `/routefinder holes origin:C-N4OD hub:Thera`
to rank entrances by gate jumps. Options include origin, hub and page. Both sides' signatures,
maximum ship size and expiry are shown. Distances exclude Zarzakh. Unknown sizes appear in the
catalog and are ineligible for routing. The AuthBot process shares a 60-second public feed cache.
The holes command uses existing routing roles and counts separately in the usage report.

### Migrate existing aa-evescout pingers

1. Install this revision in the Auth virtualenv with the existing package update procedure.
   Keep aa-evescout installed and its scheduler active during comparison.
2. From the Alliance Auth project, as the Auth service account, export the existing rules once:

       python manage.py routefinder_import_pingers /home/allianceserver/myauth/routefinder-scout.json

3. Load the exported settings in `myauth/settings/local.py`:

       import json
       from pathlib import Path
       ROUTEFINDER_SCOUT_ALERTS = json.loads(
           Path("/home/allianceserver/myauth/routefinder-scout.json").read_text()
       )

4. Review the channel IDs, hub switches, distance thresholds and mention settings in the JSON.
   Restart AuthBot and sync guild commands. Preview mode logs matching new arrivals to
   `routefinder.proximity` at INFO. Compare with the existing notifier. For the earlier
   distance case, check the production SDE before switching:

       python manage.py shell -c 'from routefinder.sde import load_gates; from routefinder.scout_catalog import gate_distances; print(gate_distances(load_gates(), 30003841).get(30002654))'

   The recorded Alsavoinon → Schoorasana result was 19 gate jumps. Current topology can change.
5. Disable the legacy `evescout.tasks.update_all_signatures` beat entry in the scheduler
   backing your deployment, reload Beat if configuration-backed, allow pending sends to finish,
   and set `"mode": "live"` in the JSON. Restart AuthBot. The first successful live poll seeds
   existing matches silently. Later new matches post independently of the home chain.
   To roll back, return to preview, restart AuthBot and re-enable the old schedule.

RouteFinder reads legacy tables only during export. Edits to the exported JSON take effect
after AuthBot restarts. Persistent Django cache preserves the active-signature baseline.
A cleared cache silently establishes a new baseline. Preview and live use separate histories.
Watchers preserve their configured jump or light-year threshold, per-hub choices, and
mention overrides. Recipient channels must belong to the configured Discord guild.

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
changes to the selected paths, signatures, size limits or reachable Wanderer chain.
One alert summarizes simultaneous changes. Unrelated map edits and provider
timestamps do not trigger alerts. The last route disappearing triggers a single
closure notice. Failed fetches or sends are retried next poll. Django's cache
holds route fingerprints and a short polling lock. Clearing it can repeat the
initial post. For shared deduplication across restarts use a persistent cache.

## Development

Python 3.12. The standalone tests use Django and Pycord with in-memory SQLite, a mocked AuthBot identity and no live Discord connection.

```sh
python -m pip install "Django>=5.2,<5.3" "py-cord>=2.6,<3"
python -m unittest discover -s tests -v
```

Keep provider normalization separate from routing. Only trusted callers may supply authorized map IDs. Discord role grants never replace the per-user provider checks.
