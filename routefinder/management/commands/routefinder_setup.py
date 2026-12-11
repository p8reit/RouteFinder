"""Local administrator setup; never send map keys through Discord."""
import getpass
import json
import os
import tempfile
from datetime import datetime, timezone
from uuid import UUID

from django.apps import apps
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

from routefinder.map_config import standalone_path, standalone_maps
from routefinder.wanderer import load_connections


class Command(BaseCommand):
    help = "Configure a standalone Wanderer map interactively (run as Auth service user)."

    def handle(self, *args, **options):
        if apps.is_installed("wanderer"):
            self.stdout.write("Managed Wanderer integration detected. Configure maps in Alliance Auth Wanderer admin.")
            return
        try:
            base = input("Wanderer HTTPS origin: ").strip().rstrip("/")
            map_id = str(UUID(input("Map UUID: ").strip()))
            groups = sorted({int(x.strip()) for x in input("Authorized Auth group IDs (comma separated): ").split(",")})
            if not groups or set(Group.objects.filter(id__in=groups).values_list("id", flat=True)) != set(groups):
                raise ValueError("Invalid groups")
            token = getpass.getpass("Map API key (hidden): ").strip()
            if not token:
                raise ValueError("Empty key")
            load_connections(base, map_id, token, now=datetime.now(timezone.utc))
            configs = [c for c in standalone_maps()
                       if (c["base_url"].rstrip("/"), c["map_id"]) != (base, map_id)]
            configs.append(dict(base_url=base, map_id=map_id, token=token, group_ids=groups))
            path = standalone_path()
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd, temp = tempfile.mkstemp(dir=path.parent)
            try:
                with os.fdopen(fd, "w") as stream:
                    json.dump(configs, stream, indent=2)
                    stream.write("\n")
                os.replace(temp, path)
            finally:
                if os.path.exists(temp):
                    os.unlink(temp)
        except (Exception, KeyboardInterrupt):
            raise CommandError("Setup failed; check map URL, UUID, API key and group IDs. Existing configuration retained.") from None
        self.stdout.write(self.style.SUCCESS("Map validated and saved. No restart required."))
