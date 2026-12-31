"""What a Retailer's crawler finds on a page, before any of it is stored."""

from dataclasses import dataclass, field
from decimal import Decimal


class Unreadable(Exception):
    """The page, or part of it, does not say what we need in a form we understand."""


@dataclass
class FoundListing:
    url: str
    title: str
    # None when the Listing is out of stock and shows no real price.
    price_egp: Decimal | None
    in_stock: bool


@dataclass
class CategoryPage:
    listings: list[FoundListing] = field(default_factory=list)
    # Why some of the page's Listings could not be read.
    problems: list[str] = field(default_factory=list)
    # Other pages of the same category. Repeats are fine.
    other_pages: list[str] = field(default_factory=list)
