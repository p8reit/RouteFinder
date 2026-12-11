"""Manage the shared staging catalog from the Auth server."""
import fcntl
import json
import os
import tempfile
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from eve_sde.models import SolarSystem
from routefinder.staging import catalog_path, read_catalog, validate_catalog


class Command(BaseCommand):
    help = "Add, import, list or remove shared staging destinations."

    def add_arguments(self, parser):
        sub = parser.add_subparsers(dest="action", required=True)
        add = sub.add_parser("add")
        add.add_argument("system")
        add.add_argument("label")
        imp = sub.add_parser("import")
        imp.add_argument("file")
        remove = sub.add_parser("remove")
        remove.add_argument("system")
        sub.add_parser("list")

    def handle(self, *args, **options):
        path = catalog_path()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        def resolve(name):
            matches = list(SolarSystem.objects.filter(name__iexact=name).values_list("name", flat=True)[:2])
            return matches[0] if len(matches) == 1 else None
        with open(path.with_suffix(".lock"), "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                records = read_catalog()
                action = options["action"]
                if action == "list":
                    self.stdout.write(json.dumps(records, indent=2))
                    return
                if action == "remove":
                    records = [r for r in records if r["system"].casefold() != options["system"].strip().casefold()]
                else:
                    incoming = ([{"system":options["system"], "label":options["label"]}]
                                if action == "add" else json.loads(Path(options["file"]).read_text()))
                    incoming = validate_catalog(incoming, resolve)
                    records = list({r["system"].casefold():r for r in records + incoming}.values())
                records = validate_catalog(records, resolve)
                fd, temp = tempfile.mkstemp(dir=path.parent)
                try:
                    with os.fdopen(fd, "w") as stream:
                        json.dump(records, stream, indent=2)
                        stream.write("\n")
                    os.replace(temp, path)
                finally:
                    if os.path.exists(temp):
                        os.unlink(temp)
            except (ValueError, OSError) as exc:
                raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Saved {len(records)} staging systems."))
