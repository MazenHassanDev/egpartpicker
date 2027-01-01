"""What is found on a Retailer's page, crawled or uploaded, before any of it is stored."""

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
    # As the page itself says, because a saved one does not tell its address.
    number: int
    page_count: int
    # How many Listings each page shows. The last one may have fewer.
    page_size: int
    # How many Listings the category has on all its pages.
    total: int
    listings: list[FoundListing] = field(default_factory=list)
    # Why some of the page's Listings could not be read.
    problems: list[str] = field(default_factory=list)


class PageReader:
    """Reads one Retailer's pages, however they were obtained. Subclasses say how.

    It knows nothing about crawling, so that uploads do not need a crawler.
    """

    home: str
    # Where each category that is crawled starts. One that is split up starts in several places.
    categories: dict[str, list[str]]

    def read_category(self, response, category):
        """Returns a CategoryPage, or raises Unreadable."""
        raise NotImplementedError

    def saved_category(self, response):
        """Which category a saved page shows, and which part of it, as in `category_parts`.

        Raises Unreadable unless it can show all of that part. A crawler knows both from the
        address it requested.
        """
        raise NotImplementedError

    def category_parts(self, category):
        """The names of the parts that only together have every Listing of the category.

        The Retailer's page of the category itself is "". The others are its subcategories.
        """
        return [""]
