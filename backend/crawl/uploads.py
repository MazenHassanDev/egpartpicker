"""Imports category pages that the maintainer saved in a browser. It never contacts a Retailer."""

import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time

from django.db import DataError, transaction
from django.utils import timezone
from scrapy.http import HtmlResponse

from catalog.matching import match_automatically
from catalog.models import Category

from . import storage
from .el_badr import ElBadrReader
from .reading import Unreadable

logger = logging.getLogger(__name__)

# The Retailers whose saved pages can be read, by slug. Not the same as those we can crawl.
READERS = {"el-badr": ElBadrReader()}


@dataclass
class CategoryReport:
    category: Category
    imported: int = 0
    new: int = 0
    # The numbers of the category's pages that were not uploaded, or could not be used.
    missing_pages: list[int] = field(default_factory=list)
    page_count: int = 0
    page_size: int = 0
    # Whether everything on the pages that could be used was read and stored.
    read_in_full: bool = True
    # Whether the whole category was read in full, so that what was not found is missing.
    complete: bool = False


@dataclass
class UploadReport:
    # Only those that had a page that could be used.
    categories: list[CategoryReport] = field(default_factory=list)
    # The name of each file that could not be used, or not all of it, and why.
    problems: list[tuple[str, str]] = field(default_factory=list)


@transaction.atomic
def import_pages(retailer, saved_on, files):
    """Stores what the files show, as it was on the day they were saved."""
    # The start of that day, so that a crawl on the same day counts as newer.
    saved_at = timezone.make_aware(datetime.combine(saved_on, time.min))
    report = UploadReport()
    pages = _read_files(READERS[retailer.slug], files, report.problems)

    known_urls = set(retailer.listings.values_list("url", flat=True))
    complete = []
    # Not in the order of the files, which must not matter.
    for category in Category:
        if category not in pages:
            continue
        category_report, found_urls = _store_category(
            retailer, category, pages[category], saved_at, known_urls, report.problems
        )
        report.categories.append(category_report)
        if category_report.complete:
            complete.append((category, found_urls))
    # Only now, because a Listing missing from one category may have moved to another.
    for category, found_urls in complete:
        storage.store_complete_upload(retailer, category, found_urls, saved_at)
    match_automatically()
    return report


def _read_files(reader, files, problems):
    """The pages that could be used, as (file name, CategoryPage) lists by category."""
    pages = defaultdict(list)
    names = {}
    for file in files:
        try:
            category, page = _read(reader, file)
            place = (category, page.page_size, page.number)
            if place in names:
                raise Unreadable(
                    f"It repeats page {page.number} of the {category.label} category, "
                    f"which is also {names[place]}."
                )
        except Unreadable as problem:
            problems.append((file.name, str(problem)))
        except Exception as problem:
            logger.exception("Could not read the uploaded file %s", file.name)
            reason = f"It could not be understood: {type(problem).__name__}: {problem}"
            problems.append((file.name, reason))
        else:
            names[place] = file.name
            pages[category].append((file.name, page))
            problems.extend((file.name, problem) for problem in page.problems)
    return pages


def _read(reader, file):
    # The address only has to be the Retailer's. Nothing is requested from it.
    response = HtmlResponse(reader.home, body=file.read())
    category = reader.saved_category(response)
    return category, reader.read_category(response, category)


def _store_category(retailer, category, named_pages, saved_at, known_urls, problems):
    """Returns the category's report, and the addresses of the Listings on its pages."""
    pages = [page for _, page in named_pages]
    report = CategoryReport(category, read_in_full=not any(page.problems for page in pages))
    found_urls = set()
    for name, page in named_pages:
        for found in page.listings:
            # Listings can move to a later page while the pages are saved, and so be seen twice.
            if found.url in found_urls:
                continue
            found_urls.add(found.url)
            try:
                storage.store_check(retailer, category, found, saved_at)
            except DataError as problem:
                problems.append((name, f"{found.title}: {problem}"))
                report.read_in_full = False
                continue
            report.imported += 1
            report.new += found.url not in known_urls
            # So that a Listing in several categories is new only once.
            known_urls.add(found.url)

    _find_missing_pages(report, pages)
    report.complete = (
        report.read_in_full
        and not report.missing_pages
        # Otherwise the category changed, or was sorted differently, between its pages.
        and {page.total for page in pages} == {len(found_urls)}
    )
    return report, found_urls


def _find_missing_pages(report, pages):
    """Pages of different sizes do not add up, so the size that most of them have counts."""
    [(report.page_size, _)] = Counter(page.page_size for page in pages).most_common(1)
    alike = [page for page in pages if page.page_size == report.page_size]
    report.page_count = max(page.page_count for page in alike)
    uploaded = {page.number for page in alike}
    report.missing_pages = [n for n in range(1, report.page_count + 1) if n not in uploaded]
