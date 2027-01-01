"""Stores what a crawl or an upload finds. Shared by every Retailer."""

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from catalog.models import CrawlFailure, Listing, PriceCheck, Retailer


@transaction.atomic
def store_check(retailer, category, found, checked_at=None):
    """Adds or refreshes the Listing and its price check.

    What is already known from after `checked_at` stays as it is.
    """
    checked_at = checked_at or timezone.now()
    listing, _ = Listing.objects.select_for_update().get_or_create(
        retailer=retailer,
        url=found.url,
        defaults={"title": found.title, "category": category},
    )
    latest = listing.price_checks.first()
    if not latest or latest.checked_at <= checked_at:
        listing.title = found.title
        listing.category = category
    if not listing.missed_at or listing.missed_at <= checked_at:
        listing.missed_crawls = 0
    listing.save(update_fields=["title", "category", "missed_crawls"])

    # The same page uploaded again is not another look at the Listing.
    same_time = listing.price_checks.filter(checked_at=checked_at).first()
    seen = (found.price_egp, found.in_stock)
    if not same_time or (same_time.price_egp, same_time.in_stock) != seen:
        PriceCheck.objects.create(
            listing=listing,
            price_egp=found.price_egp,
            in_stock=found.in_stock,
            checked_at=checked_at,
        )
    return listing


def store_part_number(listing, part_number):
    listing.part_number = part_number
    listing.details_read_at = timezone.now()
    listing.save(update_fields=["part_number", "details_read_at"])


@transaction.atomic
def store_successful_crawl(retailer, found_urls, took):
    """Counts what a crawl did not find. Only for one that read every category page in full."""
    now = timezone.now()
    retailer.last_successful_crawl_at = now
    retailer.last_successful_crawl_took = took
    retailer.save(update_fields=["last_successful_crawl_at", "last_successful_crawl_took"])
    _count_missing(Listing.objects.filter(retailer=retailer), found_urls, now)


def store_complete_upload(retailer, category, found_urls, saved_at):
    """Counts what an upload did not find. Only for one that had a whole category, read in full."""
    listings = Listing.objects.filter(retailer=retailer, category=category)
    _count_missing(listings, found_urls, saved_at)


def _count_missing(listings, found_urls, at):
    """Leaves out Listings that were found, or already counted as missing, at that time or later."""
    found_since = PriceCheck.objects.filter(checked_at__gte=at).values("listing")
    listings.filter(Q(missed_at=None) | Q(missed_at__lt=at)).exclude(url__in=found_urls).exclude(
        pk__in=found_since
    ).update(missed_crawls=F("missed_crawls") + 1, missed_at=at)


def claim_crawl(retailer):
    """Records that a crawl starts now. Returns False if the last one started too recently.

    In one step, so that two crawls started together cannot both go ahead.
    """
    now = timezone.now()
    latest = now - timedelta(hours=settings.HOURS_BETWEEN_CRAWLS)
    long_enough = Q(last_crawl_started_at=None) | Q(last_crawl_started_at__lte=latest)
    return bool(
        Retailer.objects.filter(long_enough, pk=retailer.pk).update(last_crawl_started_at=now)
    )


def store_busy_until(retailer, busy_until):
    retailer.busy_until = busy_until
    retailer.save(update_fields=["busy_until"])


def store_failure(retailer, url, reason):
    CrawlFailure.objects.create(retailer=retailer, url=url, reason=reason, failed_at=timezone.now())
