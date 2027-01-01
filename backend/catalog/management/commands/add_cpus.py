import csv
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.matching import match_automatically
from catalog.models import Cpu, Product, Socket

CPUS = Path(__file__).resolve().parents[2] / "data" / "cpus.csv"
NUMBERS = ["cores", "threads", "base_clock_mhz", "boost_clock_mhz", "tdp_watts"]
YES_OR_NO = ["integrated_graphics", "cooler_included"]
COLUMNS = ["manufacturer", "name", "part_number", "socket", *NUMBERS, *YES_OR_NO, "sources"]


class Command(BaseCommand):
    help = (
        "Adds the CPUs in a file as Products. Those that already exist are left as they are, "
        "so it can be run again. Listings that clearly sell one are matched."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "file", nargs="?", type=Path, default=CPUS, help="Without one, catalog/data/cpus.csv."
        )

    @transaction.atomic  # Either every new CPU is added, or none.
    def handle(self, *args, file, **options):
        try:
            with file.open(encoding="utf-8", newline="") as lines:
                reader = csv.DictReader(lines)
                rows = list(reader)
        except OSError as problem:
            raise CommandError(f"The file cannot be read: {problem}") from problem
        if reader.fieldnames != COLUMNS:
            raise CommandError(f"The columns must be: {', '.join(COLUMNS)}.")

        sockets = {socket.name: socket for socket in Socket.objects.all()}
        existing = {
            identity(*product)
            for product in Product.objects.values_list("manufacturer", "part_number")
        }
        seen, added, problems = set(), 0, []
        for row in rows:
            try:
                cpu = read_cpu(row, sockets)
                key = identity(cpu.manufacturer, cpu.part_number)
                if key in seen:
                    raise ValueError("It is in the file twice.")
                seen.add(key)
                # Checked even when it is not added, so that a mistake never goes unnoticed.
                cpu.full_clean(validate_constraints=key not in existing)
                if key not in existing:
                    cpu.save()
                    added += 1
            except ValidationError as problem:
                problems.append(f"{row['part_number']}: {'; '.join(problem.messages)}")
            except ValueError as problem:
                problems.append(f"{row['part_number']}: {problem}")
        if problems:
            raise CommandError("\n".join(["Nothing was added.", *problems]))
        self.stdout.write(f"Added {added} CPUs. {len(rows) - added} already existed.")
        self.stdout.write(f"Matched {match_automatically()} Listings automatically.")


def identity(manufacturer, part_number):
    """What makes two Products the same one, as the database sees it."""
    return manufacturer.lower(), part_number.lower()


def read_cpu(row, sockets):
    """A blank spec stays missing, because nobody has confirmed it."""
    if None in row or None in row.values():
        raise ValueError("It does not have one value for each column.")
    socket = row["socket"]
    if socket and socket not in sockets:
        raise ValueError(f"There is no socket “{socket}”.")
    return Cpu(
        manufacturer=row["manufacturer"],
        name=row["name"],
        part_number=row["part_number"],
        socket=sockets[socket] if socket else None,
        spec_sources="\n".join(row["sources"].split()),
        **{column: row[column] or None for column in NUMBERS},
        **{column: yes_or_no(row[column]) for column in YES_OR_NO},
    )


def yes_or_no(value):
    if value not in ("yes", "no", ""):
        raise ValueError(f"“{value}” is not yes, no or blank.")
    return {"yes": True, "no": False}.get(value)
