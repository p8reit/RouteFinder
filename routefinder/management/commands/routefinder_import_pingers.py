"""Export aa-evescout rules to a standalone RouteFinder settings file."""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from routefinder.proximity import legacy_pingers


class Command(BaseCommand):
    help = "Write existing Scout pinger rules to a new JSON config in preview mode."

    def add_arguments(self, parser):
        parser.add_argument("destination", type=Path)

    def handle(self, *args, **options):
        rules = list(legacy_pingers())
        if not rules:
            raise CommandError("No existing Scout pinger rules found.")
        path = options["destination"]
        content = json.dumps({"mode": "preview", "pingers": rules}, indent=2) + "\n"
        try:
            with path.open("x", encoding="utf-8") as output:
                output.write(content)
        except OSError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"Exported {len(rules)} pinger rules in preview mode to {path}")
