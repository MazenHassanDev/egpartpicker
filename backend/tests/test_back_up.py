import json

import pytest

from .bucket import running_bucket
from .deployed import empty_database, manage, managed


@pytest.fixture
def bucket():
    with running_bucket() as running:
        yield running


@pytest.fixture(scope="module")
def live():
    """A database with Products and an account in it."""
    with empty_database() as name:
        managed("migrate", POSTGRES_DB=name)
        managed("add_products", POSTGRES_DB=name)
        account = ["--username=maintainer", "--email=maintainer@example.com"]
        managed(
            "createsuperuser",
            "--noinput",
            *account,
            POSTGRES_DB=name,
            DJANGO_SUPERUSER_PASSWORD="secret",
        )
        yield name


def everything_in(database):
    return json.loads(managed("dumpdata", POSTGRES_DB=database))


def test_a_restored_backup_has_the_same_data(live, bucket):
    files, storage = bucket
    managed("backup_database", POSTGRES_DB=live, **storage)
    [name] = files

    with empty_database() as restored:
        managed("restore_database", name, POSTGRES_DB=restored, **storage)

        assert everything_in(restored) == everything_in(live)
        # Nothing is left for this version of the project to change.
        managed("migrate", "--check", POSTGRES_DB=restored)


def test_a_backup_is_never_restored_over_existing_data(live, bucket):
    files, storage = bucket
    managed("backup_database", POSTGRES_DB=live, **storage)
    [name] = files
    before = everything_in(live)

    refused = manage("restore_database", name, POSTGRES_DB=live, **storage)

    assert refused.returncode != 0
    assert "not empty" in refused.stderr
    assert everything_in(live) == before


def test_only_the_newest_thirty_backups_are_kept(live, bucket):
    files, storage = bucket
    old = [f"2026-11-{day:02}-211500.dump" for day in range(1, 31)]
    files |= dict.fromkeys([*old, "notes.txt"], b"")

    managed("backup_database", POSTGRES_DB=live, **storage)

    [new] = files.keys() - {*old, "notes.txt"}
    assert files.keys() == {new, *old[1:], "notes.txt"}


def test_a_failed_backup_leaves_the_others_alone(bucket):
    files, storage = bucket
    old = {f"2026-11-{day:02}-211500.dump": b"" for day in range(1, 31)}
    files |= old

    failed = manage("backup_database", POSTGRES_DB="does_not_exist", **storage)

    assert failed.returncode != 0
    assert files == old


def test_stored_backups_can_be_listed(bucket):
    files, storage = bucket
    files |= {"2026-11-01-211500.dump": b"", "2026-11-02-211500.dump": b""}

    listed = managed("restore_database", **storage)

    assert listed.split() == ["2026-11-02-211500.dump", "2026-11-01-211500.dump"]


def test_a_backup_needs_somewhere_to_go():
    refused = manage("backup_database", R2_BUCKET="")

    assert refused.returncode != 0
    assert "not set up" in refused.stderr
