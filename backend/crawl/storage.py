"""Stores what a crawl finds. Shared by every Retailer's crawler."""

from django.db import transaction
from django.utils import timezone

from catalog.models import CrawlFailure, Listing, PriceCheck


@transaction.atomic
def store_check(retailer, category, found):
    """Adds or refreshes the Listing, and always adds a price check."""
    listing, _ = Listing.objects.update_or_create(
        retailer=retailer,
        url=found.url,
        defaults={"title": found.title, "category": category},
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


def store_failure(retailer, url, reason):
    CrawlFailure.objects.create(retailer=retailer, url=url, reason=reason, failed_at=timezone.now())
