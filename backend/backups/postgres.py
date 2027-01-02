"""Runs PostgreSQL's own tools on the configured database."""

import os
import subprocess

from django.core.management.base import CommandError
from django.db import connection


def run_postgres_tool(tool, *arguments):
    database = connection.settings_dict
    environment = os.environ | {
        "PGHOST": database["HOST"],
        "PGPORT": str(database["PORT"]),
        "PGUSER": database["USER"],
        # Not an argument, which other programs on the computer could read.
        "PGPASSWORD": database["PASSWORD"],
        "PGSSLMODE": database["OPTIONS"].get("sslmode", "prefer"),
    }
    try:
        subprocess.run(
            [tool, f"--dbname={database['NAME']}", "--no-password", *arguments],
            env=environment,
            check=True,
        )
    except FileNotFoundError:
        raise CommandError(f"{tool} is not installed.") from None
    except subprocess.CalledProcessError as problem:
        raise CommandError(f"{tool} failed with status {problem.returncode}.") from None
