# RouteFinder

Alliance Auth and AuthBot route planning using SDE stargates, EVE Scout and authorized Wanderer connections. The shortest path counts each traversal as one jump. Zarzakh is excluded. Verify ship limits, bridge access and wormhole lifetime and mass before travel.

## Upgrading to role-based access

**Before restarting AuthBot**, set the existing Alliance Auth group name in `myauth/settings/local.py`. Use your actual group name in place of this example.

```python
ROUTEFINDER_COMMAND_GROUP = "Command"
```

Members must have an active, linked Alliance Auth account with `discord.access_discord` in the configured Discord guild. Only explicit members of the configured Auth group can view stats and manage RouteFinder grants. They can also route. Discord administrators and AuthBot admins have no implicit override. Missing or blank configuration disables all four commands. Start with a populated group.

Install the updated package in the Auth environment. With `routefinder` in `INSTALLED_APPS`, run these commands from the Auth project as the Auth service user.

```sh
python manage.py check
python manage.py migrate routefinder
```

Restart AuthBot and sync slash commands. Grant access to each existing Discord role that needs routing. Ordinary users lose previous routing access until granted. These grants only affect RouteFinder. They do not assign Discord roles, change channel permissions or grant any private map access.

| Command | Effect |
| --- | --- |
| `/routefinder access action:grant role:@Pilots` | Allow route, staging and staging selections |
| `/routefinder access action:revoke role:@Pilots` | Remove this grant, leaving other grants intact |
| `/routefinder access action:list` | Show granted Discord roles |
| `/routefinder stats days:30 page:1` | Private ranking by total actions, 20 users per page |

The role option uses the server role picker. The everyone role is excluded. Membership is checked on each invocation, including previously opened staging menus. Command visibility in Discord can differ from authorization.

Usage starts after deployment. Each authorized route invocation, staging search and staging selection counts once, even if the lookup fails. Denials, autocomplete, reports, role management and attached exports add no separate counts. Reports include today and up to 364 preceding UTC days. Daily counts persist until removed from the database. RouteFinder stores guild ID, Discord user ID, UTC date, action type and count. It records no routes, destinations, signatures or user names in these counters.

## Development

Python 3.12. The standalone tests use Django and Pycord with in-memory SQLite, a mocked AuthBot identity and no live Discord connection.

```sh
python -m pip install "Django>=5.2,<5.3" "py-cord>=2.6,<3"
python -m unittest discover -s tests -v
```

Keep provider normalization separate from routing. Only trusted callers may supply authorized map IDs. Discord role grants never replace the per-user provider checks.
