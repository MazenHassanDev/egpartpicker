"""Imports category pages that the maintainer saved in a browser. It never contacts a Retailer."""

import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, time

from django.db import DataError, transaction
from django.utils import timezone
from scrapy.http import HtmlResponse

from catalog.matching import match_automatically

from . import storage
from .el_badr import ElBadrReader
from .reading import Unreadable

logger = logging.getLogger(__name__)

# The Retailers whose saved pages can be read, by slug. Not the same as those we can crawl.
READERS = {"el-badr": ElBadrReader()}


@dataclass
class UploadReport:
    imported: int = 0
    new: int = 0
    # The name of each file that could not be used, or not all of it, and why.
    problems: list[tuple[str, str]] = field(default_factory=list)
    # The numbers of the category's pages that were not uploaded, or could not be used.
    missing_pages: list[int] = field(default_factory=list)
    # None when no page could be used, so that how many there are is not known.
    page_count: int | None = None
    page_size: int | None = None
    # Whether the whole category was read in full, so that what was not found is missing.
    complete: bool = False


@transaction.atomic
def import_pages(retailer, category, saved_on, files):
    """Stores what the files show, as it was on the day they were saved."""
    # The start of that day, so that a crawl on the same day counts as newer.
    saved_at = timezone.make_aware(datetime.combine(saved_on, time.min))
    reader = READERS[retailer.slug]
    report = UploadReport()
    pages = {}
    read_in_full = True
    for file in files:
        try:
            page = _read(reader, file, category)
            place = (page.page_size, page.number)
            if place in pages:
                raise Unreadable(f"It repeats page {page.number}, which is also {pages[place][0]}.")
        except Unreadable as problem:
            report.problems.append((file.name, str(problem)))
        except Exception as problem:
            logger.exception("Could not read the uploaded file %s", file.name)
            reason = f"It could not be understood: {type(problem).__name__}: {problem}"
            report.problems.append((file.name, reason))
        else:
            pages[place] = (file.name, page)
            report.problems.extend((file.name, problem) for problem in page.problems)
            read_in_full = read_in_full and not page.problems

    known_urls = set(retailer.listings.values_list("url", flat=True))
    found_urls = set()
    for name, page in pages.values():
        for found in page.listings:
            # Listings can move to a later page while the pages are saved, and so be seen twice.
            if found.url in found_urls:
                continue
            found_urls.add(found.url)
            try:
                storage.store_check(retailer, category, found, saved_at)
            except DataError as problem:
                report.problems.append((name, f"{found.title}: {problem}"))
                read_in_full = False
                continue
            report.imported += 1
            report.new += found.url not in known_urls

    if pages:
        _find_missing_pages(report, [page for _, page in pages.values()])
        report.complete = (
            read_in_full
            and not report.missing_pages
            # Otherwise the category changed, or was sorted differently, between its pages.
            and {page.total for _, page in pages.values()} == {len(found_urls)}
        )
    if report.complete:
        storage.store_complete_upload(retailer, category, found_urls, saved_at)
    match_automatically()
    return report


def _read(reader, file, category):
    # The address only has to be the Retailer's. Nothing is requested from it.
    response = HtmlResponse(reader.home, body=file.read())
    reader.check_saved(response, category)
    return reader.read_category(response, category)


def _find_missing_pages(report, pages):
    """Pages of different sizes do not add up, so the size that most of them have counts."""
    [(report.page_size, _)] = Counter(page.page_size for page in pages).most_common(1)
    alike = [page for page in pages if page.page_size == report.page_size]
    report.page_count = max(page.page_count for page in alike)
    uploaded = {page.number for page in alike}
    report.missing_pages = [n for n in range(1, report.page_count + 1) if n not in uploaded]
