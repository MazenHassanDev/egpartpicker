"""What a Build costs, which Offers that price comes from, and which prices are old."""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from .builds import Parts, each
from .models import Listing, Product


@dataclass(frozen=True)
class BuildPrice:
    # None when no part has a price, which is not the same as costing nothing.
    total_egp: Decimal | None
    # The Offer counted for each part, arranged as the parts are. None if there is no part or it
    # has no price.
    offers: dict[str, Listing | None | list[Listing | None]]
    some_parts_unpriced: bool


def price(parts: Parts) -> BuildPrice:
    offers = {
        category: [_offer(product) for product in chosen]
        if isinstance(chosen, list)
        else _offer(chosen)
        for category, chosen in parts.items()
    }
    counted = [offer.price_egp for offer in each(offers) if offer]
    return BuildPrice(
        total_egp=sum(counted) if counted else None,
        offers=offers,
        some_parts_unpriced=len(counted) < sum(1 for product in each(parts) if product),
    )


def _offer(product):
    return product and default_offer(product)


def default_offer(product: Product) -> Listing | None:
    """The cheapest Offer in stock. The Product must come from `find_parts`, with its Offers."""
    return min(
        (offer for offer in product.offers if offer.in_stock and offer.price_egp is not None),
        key=lambda offer: offer.price_egp,
        default=None,
    )


def is_old(offer: Listing) -> bool:
    """Whether the Offer has a price that may be outdated. It counts like any other."""
    limit = timezone.now() - timedelta(days=settings.OLD_PRICE_DAYS)
    return offer.price_egp is not None and offer.last_checked_at < limit
