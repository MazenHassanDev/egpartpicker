import tempfile
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from backups.postgres import run_postgres_tool
from backups.store import BackupStore


class Command(BaseCommand):
    help = "Loads a stored copy into the configured database, which must be empty."

    def add_arguments(self, parser):
        parser.add_argument("name", nargs="?", help="Without one, the stored copies are listed.")

    def handle(self, name, **options):
        store = BackupStore()
        names = store.names()
        if not name:
            self.stdout.write("\n".join(names) or "There are no backups.")
            return
        if name not in names:
            raise CommandError(f"There is no backup named {name}.")
        database = connection.settings_dict["NAME"]
        if connection.introspection.table_names():
            raise CommandError(f"The database {database} is not empty, so nothing was restored.")
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "backup"
            store.download(name, file)
            # All of it or nothing. Whoever restores it owns it, whoever owned the original.
            run_postgres_tool(
                "pg_restore",
                "--single-transaction",
                "--exit-on-error",
                "--no-owner",
                "--no-privileges",
                str(file),
            )
        self.stdout.write(f"Restored {name} into {database}.")
