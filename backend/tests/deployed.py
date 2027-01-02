"""Databases and settings of their own, for tests that run the project as a separate program."""

import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import psycopg
from django.conf import settings
from psycopg import sql

BACKEND = Path(__file__).resolve().parents[1]
PRODUCTION = {"DJANGO_DEBUG": "", "DJANGO_SECRET_KEY": "only-for-this-test-" * 4}


@contextmanager
def empty_database():
    """Yields the name of a new database, which is deleted afterwards."""
    server = settings.DATABASES["default"]
    name = f"test_deployed_{uuid4().hex}"
    with psycopg.connect(
        host=server["HOST"],
        port=server["PORT"],
        user=server["USER"],
        password=server["PASSWORD"],
        dbname="postgres",
        autocommit=True,
    ) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            yield name
        finally:
            connection.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
            )


def manage(*arguments, **environment):
    """Runs manage.py, and returns what happened."""
    return subprocess.run(
        [sys.executable, "manage.py", *arguments],
        cwd=BACKEND,
        env=os.environ | environment,
        capture_output=True,
        text=True,
    )


def managed(*arguments, **environment):
    """The same, for what should succeed. Returns what it printed."""
    done = manage(*arguments, **environment)
    assert done.returncode == 0, done.stderr
    return done.stdout
