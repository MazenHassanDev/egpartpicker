"""What a Build costs, and which Offers that price comes from."""

from dataclasses import dataclass
from decimal import Decimal

from .builds import Parts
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
    counted = [offer.price_egp for offer in _each(offers) if offer]
    return BuildPrice(
        total_egp=sum(counted) if counted else None,
        offers=offers,
        some_parts_unpriced=len(counted) < sum(1 for product in _each(parts) if product),
    )


def _each(by_category):
    for chosen in by_category.values():
        yield from chosen if isinstance(chosen, list) else [chosen]


def _offer(product):
    return product and default_offer(product)


def default_offer(product: Product) -> Listing | None:
    """The cheapest Offer in stock. The Product must come from `find_parts`, with its Offers."""
    return min(
        (offer for offer in product.offers if offer.in_stock and offer.price_egp is not None),
        key=lambda offer: offer.price_egp,
        default=None,
    )
