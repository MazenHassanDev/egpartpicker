"""Stores what a crawl finds. Shared by every Retailer's crawler."""

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from catalog.models import CrawlFailure, Listing, PriceCheck


@transaction.atomic
def store_check(retailer, category, found):
    """Adds or refreshes the Listing, and always adds a price check."""
    listing, _ = Listing.objects.update_or_create(
        retailer=retailer,
        url=found.url,
        defaults={"title": found.title, "category": category, "missed_crawls": 0},
    )
    PriceCheck.objects.create(
        listing=listing,
        price_egp=found.price_egp,
        in_stock=found.in_stock,
        checked_at=timezone.now(),
    )
    return listing


def store_part_number(listing, part_number):
    listing.part_number = part_number
    listing.details_read_at = timezone.now()
    listing.save(update_fields=["part_number", "details_read_at"])


@transaction.atomic
def store_successful_crawl(retailer, found_urls, took):
    """Counts what a crawl did not find. Only for one that read every category page in full."""
    retailer.last_successful_crawl_at = timezone.now()
    retailer.last_successful_crawl_took = took
    retailer.save(update_fields=["last_successful_crawl_at", "last_successful_crawl_took"])
    missing = Listing.objects.filter(retailer=retailer).exclude(url__in=found_urls)
    missing.update(missed_crawls=F("missed_crawls") + 1)


def listings_left_to_open(retailer):
    """How many more Listings may be opened for a part number today."""
    opened = Listing.objects.filter(
        retailer=retailer, details_read_at__date=timezone.localdate()
    ).count()
    return max(0, settings.LISTINGS_OPENED_PER_DAY - opened)


def store_busy_until(retailer, busy_until):
    retailer.busy_until = busy_until
    retailer.save(update_fields=["busy_until"])


def store_failure(retailer, url, reason):
    CrawlFailure.objects.create(retailer=retailer, url=url, reason=reason, failed_at=timezone.now())
