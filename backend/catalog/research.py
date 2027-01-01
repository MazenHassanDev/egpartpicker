"""What the research-products skill found out about each Listing, kept in a file by category.

The file is also the skill's saved progress: a Listing in it is finished. See
`.claude/skills/research-products/SKILL.md`.
"""

import csv
from typing import NamedTuple

from django.conf import settings

from .management.commands.add_products import FILES, identity, read_rows
from .matching import product_sold
from .models import Listing, Product

# The Listing as it was when researched, then either the Product it sells or why that is unclear.
COLUMNS = ["url", "title", "listing_part_number", "manufacturer", "part_number", "reason"]


class Comparison(NamedTuple):
    """Pairs of a finding and the Product that the matcher picks for it."""

    agree: list
    disagree: list
    nothing: list


def file_name(category):
    return next((name for name, file in FILES.items() if file.model.CATEGORY == category), None)


def read_findings(path):
    """Raises a ValueError that says what is wrong with the file, if anything is."""
    if not path.exists():
        return []
    findings, seen = [], set()
    for line, row in read_rows(path, COLUMNS):
        problem = mistake(row) or (row["url"] in seen and "This Listing is in the file twice.")
        if problem:
            raise ValueError(f"line {line}: {problem}")
        seen.add(row["url"])
        findings.append(row)
    return findings


def mistake(row):
    if None in row or None in row.values():
        return "It does not have one value for each column."
    if not row["url"] or not row["title"]:
        return "It needs the Listing's address and title."
    product = [bool(row["manufacturer"]), bool(row["part_number"])]
    if any(product) != all(product) or all(product) == bool(row["reason"]):
        return "Give either a Product or a reason why it is not clear which one it is."
    return None


def left_to_research(category, findings, out_of_stock=False):
    """Unmatched Listings that can be bought. One whose title changed since is researched again.

    With `out_of_stock`, those that the Retailer says are out of stock follow them.
    """
    finished = {(row["url"], row["title"]) for row in findings}
    listings = (
        Listing.objects.awaiting_review()
        .filter(category=category, missed_crawls__lt=settings.MISSED_CRAWLS_BEFORE_UNAVAILABLE)
        .with_latest_check()
        .filter(in_stock__in=[True, False] if out_of_stock else [True])
        .order_by("-in_stock", "title", "pk")
    )
    return [one for one in listings if (one.url, one.title) not in finished]


def picks(listing, products):
    """What the matcher picks for a Listing as it is, and when its part number is not known.

    An upload does not know the part number, so both must be right.
    """
    without_number = Listing(url=listing.url, title=listing.title, category=listing.category)
    return [product_sold(listing, products), product_sold(without_number, products)]


def compare(findings, category):
    """Compares the matcher, as if matching by title were on, with the findings."""
    products = list(Product.objects.filter(category=category))
    by_identity = {identity(one): one for one in products}
    result = Comparison([], [], [])
    for row in findings:
        found = by_identity.get((row["manufacturer"].lower(), row["part_number"].lower()))
        if row["part_number"] and not found:
            raise ValueError(f"There is no Product {row['part_number']}, for “{row['title']}”.")
        listing = Listing(
            url=row["url"],
            title=row["title"],
            category=category,
            part_number=row["listing_part_number"],
        )
        picked = [one for one in picks(listing, products) if one]
        wrong = [one for one in picked if one != found]
        if wrong:
            result.disagree.append((row, wrong[0]))
        elif picked:
            result.agree.append((row, found))
        else:
            result.nothing.append((row, None))
    return result


def would_be_matched(listings, products):
    """Pairs of a Listing and the Product that the matcher would pick for it."""
    return [
        (listing, next(filter(None, picked)))
        for listing in listings
        if any(picked := picks(listing, products))
    ]


def write_listings(listings, file):
    """In the columns of the findings, so that only the rest is left to fill in."""
    writer = csv.DictWriter(file, COLUMNS, restval="", lineterminator="\n")
    writer.writeheader()
    for one in listings:
        writer.writerow(
            {"url": one.url, "title": one.title, "listing_part_number": one.part_number}
        )
