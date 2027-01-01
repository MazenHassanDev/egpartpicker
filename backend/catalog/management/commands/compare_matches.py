import io
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.management.commands.add_products import DATA, FILES
from catalog.models import Listing, Product
from catalog.research import compare, file_name, read_findings, would_be_matched


class Command(BaseCommand):
    help = (
        "Compares what the matcher picks for each Listing with what the research-products skill "
        "found, as if matching by title were on. Prints Markdown, and changes nothing."
    )

    def add_arguments(self, parser):
        categories = [file.model.CATEGORY.value for file in FILES.values()]
        parser.add_argument("category", choices=categories)
        parser.add_argument("--folder", type=Path, default=DATA)

    def handle(self, *args, category, folder, **options):
        name = file_name(category)
        waiting = list(Listing.objects.awaiting_review().filter(category=category))
        try:
            findings = read_findings(folder / "research" / name)
            with transaction.atomic():
                call_command("add_products", folder, stdout=io.StringIO())
                result = compare(findings, category)
                researched = {row["url"] for row in findings}
                others = would_be_matched(
                    [one for one in waiting if one.url not in researched],
                    list(Product.objects.filter(category=category)),
                )
                transaction.set_rollback(True)
        except ValueError as problem:
            raise CommandError(f"research/{name}: {problem}") from problem

        self.section("Both agree", ["Title", "Product"], map(agreed, result.agree))
        self.section("They disagree", ["Title", "Found", "Picked"], map(disagreed, result.disagree))
        self.section(
            "The matcher picks nothing", ["Title", "Found"], map(unmatched, result.nothing)
        )
        self.section(
            "Not researched, but would be matched",
            ["Title", "Picked"],
            [(listing.title, str(product)) for listing, product in others],
        )

    def section(self, heading, columns, rows):
        rows = list(rows)
        self.stdout.write(f"\n## {heading} ({len(rows)})\n")
        if rows:
            for cells in (columns, ["---"] * len(columns), *rows):
                cells = (cell.replace("|", "\\|") for cell in cells)
                self.stdout.write(f"| {' | '.join(cells)} |")


def agreed(pair):
    row, product = pair
    return row["title"], str(product)


def disagreed(pair):
    row, product = pair
    return row["title"], outcome(row), str(product)


def unmatched(pair):
    row, _ = pair
    return row["title"], outcome(row)


def outcome(row):
    return row["reason"] or f"{row['manufacturer']} {row['part_number']}"
