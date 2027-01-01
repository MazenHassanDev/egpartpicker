import csv
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction

from catalog.matching import match_automatically
from catalog.models import (
    BiosSupport,
    BiosSupportLevel,
    Case,
    Chipset,
    Cooler,
    Cpu,
    CpuGeneration,
    GraphicsCard,
    Memory,
    Motherboard,
    PowerSupply,
    Product,
    Socket,
    Storage,
)

ADDED, FILLED_IN, UNCHANGED = "added", "filled in", "unchanged"
DATA = Path(__file__).resolve().parents[2] / "data"
BIOS_LEVELS = {
    "any": BiosSupportLevel.ANY_VERSION,
    "newer": BiosSupportLevel.NEWER_VERSION,
    "never": BiosSupportLevel.NEVER,
}


@dataclass(frozen=True)
class ProductFile:
    model: type[Product]
    # Columns that are fields of the model. How one is read depends on the kind of field.
    specs: tuple[str, ...]
    has_bios_support: bool = False
    has_sockets: bool = False  # Several, unlike the one socket of a CPU or motherboard.

    @property
    def columns(self):
        links = ["bios_support"] if self.has_bios_support else []
        links += ["sockets"] if self.has_sockets else []
        return ["manufacturer", "name", "part_number", *self.specs, *links, "sources"]


# In this order, because a motherboard's BIOS support names the generations of the CPUs.
FILES = {
    "cpus.csv": ProductFile(
        Cpu,
        (
            "socket",
            "generation",
            "cores",
            "threads",
            "base_clock_mhz",
            "boost_clock_mhz",
            "tdp_watts",
            "integrated_graphics",
            "cooler_included",
        ),
    ),
    "motherboards.csv": ProductFile(
        Motherboard,
        (
            "socket",
            "motherboard_chipset",
            "form_factor",
            "memory_type",
            "memory_slots",
            "max_memory_gb",
            "m2_slots",
            "sata_ports",
        ),
        has_bios_support=True,
    ),
    "memory.csv": ProductFile(
        Memory, ("memory_type", "modules", "capacity_gb", "speed_mts", "cas_latency")
    ),
    "graphics_cards.csv": ProductFile(
        GraphicsCard, ("chipset", "memory_gb", "length_mm", "power_watts")
    ),
    "storage.csv": ProductFile(Storage, ("storage_type", "connection", "capacity_gb")),
    "power_supplies.csv": ProductFile(PowerSupply, ("capacity_watts",)),
    "cases.csv": ProductFile(
        Case,
        (
            "largest_motherboard",
            "max_cooler_height_mm",
            "max_graphics_card_mm",
            "max_radiator_120_mm",
            "max_radiator_140_mm",
        ),
    ),
    "coolers.csv": ProductFile(
        Cooler, ("cooler_type", "height_mm", "radiator_mm"), has_sockets=True
    ),
}
# Kinds that the files define, so a new name in one is created, and reported.
DEFINED_BY_FILES = (CpuGeneration, Chipset)


class Command(BaseCommand):
    help = (
        "Adds the Products in the files of every category. Those that already exist only have "
        "their blank specs filled in, so it can be run again. Listings that clearly sell one "
        "are matched."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "folder", nargs="?", type=Path, default=DATA, help="Without one, catalog/data."
        )

    @transaction.atomic  # Every file is added, or nothing is.
    def handle(self, *args, folder, **options):
        before = {
            model: set(model.objects.values_list("name", flat=True)) for model in DEFINED_BY_FILES
        }
        seen, results = set(), []
        for name, file in FILES.items():
            # Stops at the first file with mistakes, because they can cause false ones in the next.
            results.append(f"{name}: {add_file(folder / name, file, seen)}")
        for result in results:
            self.stdout.write(result)
        for model, names in before.items():
            new = model.objects.exclude(name__in=names)
            if new:
                label = model._meta.verbose_name_plural
                self.stdout.write(f"New {label}: {', '.join(map(str, new))}.")
        self.stdout.write(f"Matched {match_automatically()} Listings automatically.")


def add_file(path, file, seen):
    """Returns what was done. `seen` has the identities in earlier files, and gets these too."""
    try:
        rows = read_rows(path, file.columns)
    except ValueError as problem:
        raise CommandError(f"Nothing was added.\n{path.name}: {problem}") from problem
    existing = {identity(product): product for product in file.model.objects.all()}
    results, problems = Counter(), []
    for line, row in rows:
        try:
            results[add_row(row, file, existing, seen)] += 1
        except (ValidationError, ValueError) as problem:
            message = "; ".join(getattr(problem, "messages", [str(problem)]))
            problems.append(f"{path.name}, line {line} ({row['part_number']}): {message}")
    if problems:
        raise CommandError("\n".join(["Nothing was added.", *problems]))
    return (
        f"added {results[ADDED]}, filled in blank specs of {results[FILLED_IN]}, "
        f"left {results[UNCHANGED]} as they were."
    )


def add_row(row, file, existing, seen):
    product = read_product(row, file)
    key = identity(product)
    if key in seen:
        raise ValueError("It is in the files twice.")
    seen.add(key)
    # Checked even when it exists, so that a mistake never goes unnoticed.
    product.full_clean(validate_constraints=key not in existing)
    support = read_bios_support(row["bios_support"]) if file.has_bios_support else []
    sockets = read_sockets(row["sockets"]) if file.has_sockets else []
    if key not in existing:
        product.save()
        add_bios_support(product, support)
        add_sockets(product, sockets)
        return ADDED
    filled_in = fill_in_blanks(existing[key], product, file.specs)
    filled_in |= add_bios_support(existing[key], support)
    filled_in |= add_sockets(existing[key], sockets)
    if not filled_in:
        return UNCHANGED
    add_sources(existing[key], product.spec_sources)
    return FILLED_IN


def read_rows(path, columns):
    """Every row, with the number of the line it ends on."""
    try:
        with path.open(encoding="utf-8", newline="") as lines:
            reader = csv.DictReader(lines)
            rows = [(reader.line_num, row) for row in reader]
    except (OSError, UnicodeDecodeError, csv.Error) as problem:
        raise ValueError(f"It cannot be read: {problem}") from problem
    if reader.fieldnames != columns:
        raise ValueError(f"The columns must be: {', '.join(columns)}.")
    return rows


def identity(product):
    """What makes two Products the same one, as the database sees it."""
    return product.manufacturer.lower(), product.part_number.lower()


def read_product(row, file):
    """A blank spec stays missing, because nobody has confirmed it."""
    if None in row or None in row.values():
        raise ValueError("It does not have one value for each column.")
    return file.model(
        manufacturer=row["manufacturer"],
        name=row["name"],
        part_number=row["part_number"],
        spec_sources="\n".join(row["sources"].split()),
        **{spec: read_spec(file.model._meta.get_field(spec), row[spec]) for spec in file.specs},
    )


def read_spec(field, value):
    if not value:
        return None
    if field.related_model is Socket:
        return named(Socket, value, "socket")
    if field.related_model in DEFINED_BY_FILES:
        return get_or_create(field.related_model, value)
    if isinstance(field, models.BooleanField):
        return yes_or_no(value)
    return value  # The model checks numbers and choices.


def named(model, name, label):
    found = model.objects.filter(name=name).first()
    if not found:
        raise ValueError(f"There is no {label} “{name}”.")
    return found


def get_or_create(model, name):
    """For a CPU generation or Chipset, which the files define."""
    found = model.objects.filter(name=name).first()
    if not found:
        found = model(name=name)
        found.full_clean()
        found.save()
    return found


def yes_or_no(value):
    if value not in ("yes", "no"):
        raise ValueError(f"“{value}” is not yes, no or blank.")
    return value == "yes"


def read_bios_support(text):
    """Reads “Ryzen 7000 = any; Ryzen 9000 = newer 2613; Ryzen 3000 = never”."""
    support = {}  # By generation.
    for entry in filter(None, map(str.strip, text.split(";"))):
        name, _, value = (part.strip() for part in entry.partition("="))
        level, _, version = value.partition(" ")
        if level not in BIOS_LEVELS or (version and level != "newer"):
            raise ValueError(
                f"“{value or entry}” is not BIOS support. Give a CPU generation, “=”, and any, "
                "newer, newer with a version, or never."
            )
        generation = named(CpuGeneration, name, "CPU generation")
        if generation in support:
            raise ValueError(f"It has the BIOS support of “{name}” twice.")
        support[generation] = BiosSupport(
            generation=generation, level=BIOS_LEVELS[level], minimum_version=version or None
        )
        support[generation].clean_fields(exclude=["motherboard"])
    return list(support.values())


def read_sockets(text):
    """Reads “AM4; AM5; LGA1700”."""
    names = [name for name in map(str.strip, text.split(";")) if name]
    if len(set(names)) != len(names):
        raise ValueError("It has a socket twice.")
    return [named(Socket, name, "socket") for name in names]


def fill_in_blanks(product, from_file, specs):
    """Returns whether anything was blank. What is already there is never changed."""
    blank = [
        field
        for field in specs
        if getattr(product, field) is None and getattr(from_file, field) is not None
    ]
    for field in blank:
        setattr(product, field, getattr(from_file, field))
    if blank:
        product.save(update_fields=blank)
    return bool(blank)


def add_sources(product, sources):
    """Adds the links that are not there yet, after what is."""
    lines = product.spec_sources.splitlines()
    lines += [source for source in sources.splitlines() if source not in lines]
    product.spec_sources = "\n".join(lines)
    product.save(update_fields=["spec_sources"])


def add_bios_support(motherboard, support):
    """The same for BIOS support. Of a generation already there, only the version can be blank."""
    if not support:  # Always so for other categories.
        return False
    existing = {one.generation: one for one in motherboard.bios_support.all()}
    changed = False
    for from_file in support:
        already = existing.get(from_file.generation)
        if not already:
            from_file.motherboard = motherboard
            from_file.save()
            changed = True
        elif (
            already.level == from_file.level
            and from_file.minimum_version
            and not already.minimum_version
        ):
            already.minimum_version = from_file.minimum_version
            already.save(update_fields=["minimum_version"])
            changed = True
    return changed


def add_sockets(cooler, sockets):
    """Sets them only if it has none, because any that are there count as the whole list."""
    if not sockets or cooler.sockets.exists():
        return False
    cooler.sockets.set(sockets)
    return True
