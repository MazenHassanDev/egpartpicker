from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Exists, OuterRef

from catalog.management.commands.add_products import DATA, identity, read_rows
from catalog.models import Listing, Product, ReviewDecision
from catalog.suggestions import add_suggestions

# The Listing as it was when checked, the Product it sells, and what was compared.
COLUMNS = ["url", "title", "listing_part_number", "manufacturer", "part_number", "checked"]


class Command(BaseCommand):
    help = (
        "Makes the Matches in data/matched_by_hand.csv, which the maintainer has reviewed. Leaves "
        "alone every Listing that has changed since, or that anybody has decided about, so it can "
        "be run again."
    )

    def add_arguments(self, parser):
        parser.add_argument("file", nargs="?", type=Path, default=DATA / "matched_by_hand.csv")

    @transaction.atomic  # Every Match is made, or none is.
    def handle(self, *args, file, **options):
        try:
            rows = read_rows(file, COLUMNS)
            matches, skipped = read_matches(rows)
        except ValueError as problem:
            raise CommandError(f"Nothing was matched.\n{file.name}: {problem}") from problem
        add_suggestions(listing for listing, _ in matches)
        for listing, product in matches:
            listing.decide(product=product, suggestions=listing.suggestions)
        for reason in skipped:
            self.stdout.write(f"Skipped {reason}")
        self.stdout.write(f"Matched {len(matches)} Listings, skipped {len(skipped)}.")


def read_matches(rows):
    """Pairs of a Listing and its Product, and why each of the other Listings is left alone."""
    products = {identity(product): product for product in Product.objects.all()}
    decided = ReviewDecision.objects.filter(listing=OuterRef("pk"))
    listings = {
        listing.url: listing
        for listing in Listing.objects.filter(url__in=[row["url"] for _, row in rows])
        .annotate(decided=Exists(decided))
        # So that a decision made by the maintainer at the same time is not replaced.
        .select_for_update(of=("self",))
    }
    matches, skipped, seen = [], [], set()
    for line, row in rows:
        if None in row or not all(
            row[column] for column in COLUMNS if column != "listing_part_number"
        ):
            raise ValueError(f"line {line}: Only listing_part_number can be blank.")
        if row["url"] in seen:
            raise ValueError(f"line {line}: This Listing is in the file twice.")
        seen.add(row["url"])
        product = products.get((row["manufacturer"].lower(), row["part_number"].lower()))
        if not product:
            raise ValueError(
                f"line {line}: There is no Product {row['part_number']}. Run add_products first."
            )
        listing = listings.get(row["url"])
        if not listing:
            skipped.append(f"{row['url']}: there is no such Listing.")
        elif listing.decided or listing.product_id or listing.ignored:
            skipped.append(f"{row['url']}: it has already been decided about.")
        elif (listing.title, listing.part_number) != (row["title"], row["listing_part_number"]):
            skipped.append(f"{row['url']}: its title or part number has changed since.")
        elif listing.category != product.category:
            raise ValueError(f"line {line}: The Product is of another category than the Listing.")
        else:
            matches.append((listing, product))
    return matches, skipped
