from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from catalog.management.commands.add_products import DATA
from catalog.models import Category
from catalog.research import file_name, left_to_research, read_findings, write_listings

BATCH = 50


class Command(BaseCommand):
    help = (
        "Prints the next Listings of a category whose Product is not known yet, as CSV. Used by "
        "the research-products skill. It leaves out those already in data/research/."
    )

    def add_arguments(self, parser):
        parser.add_argument("category", choices=Category.values)
        parser.add_argument("--limit", type=int, default=BATCH)
        parser.add_argument(
            "--out-of-stock",
            action="store_true",
            help="Also give out Listings that are out of stock, after those in stock.",
        )
        parser.add_argument("--folder", type=Path, default=DATA)

    def handle(self, *args, category, limit, out_of_stock, folder, **options):
        # A category without a file for its Products yet has no findings either.
        name = file_name(category)
        try:
            findings = read_findings(folder / "research" / name) if name else []
        except ValueError as problem:
            raise CommandError(f"research/{name}: {problem}") from problem
        listings = left_to_research(category, findings, out_of_stock)
        write_listings(listings[:limit], self.stdout)
        self.stderr.write(f"{len(listings)} Listings left to research.")
