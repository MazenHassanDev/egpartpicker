import tempfile
from datetime import UTC, datetime
from pathlib import Path

from django.core.management.base import BaseCommand

from backups.postgres import run_postgres_tool
from backups.store import SUFFIX, BackupStore

# One is made each night. They are counted rather than aged, so that if new ones stop being made,
# the old ones stay.
BACKUPS_KEPT = 30


class Command(BaseCommand):
    help = f"Stores a copy of the database, and keeps the newest {BACKUPS_KEPT}."

    def handle(self, **options):
        store = BackupStore()
        name = f"{datetime.now(UTC):%Y-%m-%d-%H%M%S}{SUFFIX}"
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / name
            run_postgres_tool("pg_dump", "--format=custom", f"--file={file}")
            store.upload(file, name)
            size = file.stat().st_size
        for old in store.names()[BACKUPS_KEPT:]:
            store.delete(old)
        self.stdout.write(f"Stored {name} ({size / 1_000_000:.1f} MB).")
