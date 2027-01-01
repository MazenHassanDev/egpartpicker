import csv
from dataclasses import dataclass
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import models, transaction

from catalog.matching import match_automatically
from catalog.models import (
    BiosSupport,
    BiosSupportLevel,
    Cpu,
    CpuGeneration,
    Motherboard,
    Product,
    Socket,
)

DATA = Path(__file__).resolve().parents[2] / "data"
BIOS_SUPPORT = "bios_support"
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
    # Columns that are not, and are read by code of their own.
    others: tuple[str, ...] = ()

    @property
    def columns(self):
        return ["manufacturer", "name", "part_number", *self.specs, *self.others, "sources"]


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
        others=(BIOS_SUPPORT,),
    ),
}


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
        seen, problems, results = set(), [], []
        for name, file in FILES.items():
            try:
                rows = read_rows(folder / name, file.columns)
            except ValueError as problem:
                problems.append(f"{name}: {problem}")
                continue
            existing = {identity(product): product for product in file.model.objects.all()}
            added = filled = 0
            for line, row in rows:
                try:
                    product = read_product(row, file)
                    key = identity(product)
                    if key in seen:
                        raise ValueError("It is in the files twice.")
                    seen.add(key)
                    # Checked even when it exists, so that a mistake never goes unnoticed.
                    product.full_clean(validate_constraints=key not in existing)
                    support = read_bios_support(row.get(BIOS_SUPPORT, ""))
                    if key in existing:
                        changed = fill_in_blanks(existing[key], product, file.specs)
                        changed |= add_bios_support(existing[key], support)
                        filled += changed
                    else:
                        product.save()
                        add_bios_support(product, support)
                        added += 1
                except ValidationError as problem:
                    messages = "; ".join(problem.messages)
                    problems.append(f"{name}, line {line} ({row['part_number']}): {messages}")
                except ValueError as problem:
                    problems.append(f"{name}, line {line} ({row['part_number']}): {problem}")
            results.append(
                f"{name}: added {added}, filled in blank specs of {filled}, "
                f"left {len(rows) - added - filled} as they were."
            )
        if problems:
            raise CommandError("\n".join(["Nothing was added.", *problems]))
        for result in results:
            self.stdout.write(result)
        self.stdout.write(f"Matched {match_automatically()} Listings automatically.")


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
    if field.related_model is CpuGeneration:
        return generation_of_cpu(value)
    if isinstance(field, models.BooleanField):
        return yes_or_no(value)
    return value  # The model checks numbers and choices.


def named(model, name, label):
    found = model.objects.filter(name=name).first()
    if not found:
        raise ValueError(f"There is no {label} “{name}”.")
    return found


def generation_of_cpu(name):
    """The CPU file is what defines the generations, so a new one is created."""
    generation = CpuGeneration.objects.filter(name=name).first()
    if not generation:
        generation = CpuGeneration(name=name)
        generation.full_clean()
        generation.save()
    return generation


def yes_or_no(value):
    if value not in ("yes", "no"):
        raise ValueError(f"“{value}” is not yes, no or blank.")
    return value == "yes"


def read_bios_support(text):
    """Reads “Ryzen 7000 = any; Ryzen 9000 = newer 2613; Ryzen 3000 = never”."""
    support = {}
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
    return support


def fill_in_blanks(product, from_file, specs):
    """Returns whether anything was blank. What is already there is never changed."""
    blank = [
        field
        for field in (*specs, "spec_sources")
        if getattr(product, field) in (None, "") and getattr(from_file, field) not in (None, "")
    ]
    for field in blank:
        setattr(product, field, getattr(from_file, field))
    if blank:
        product.save(update_fields=blank)
    return bool(blank)


def add_bios_support(motherboard, support):
    """The same for BIOS support. Of a generation already there, only the version can be blank."""
    if not support:
        return False
    existing = {one.generation: one for one in motherboard.bios_support.all()}
    changed = False
    for generation, from_file in support.items():
        already = existing.get(generation)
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
