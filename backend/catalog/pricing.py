"""What a Build costs, and which Offers that price comes from."""

from dataclasses import dataclass
from decimal import Decimal

from .models import Listing, Product


@dataclass(frozen=True)
class BuildPrice:
    # None when no part has a price, which is not the same as costing nothing.
    total_egp: Decimal | None
    # The Offer counted for each category. None if there is no part or it has no price.
    offers: dict[str, Listing | None]
    some_parts_unpriced: bool


def price(parts: dict[str, Product | None]) -> BuildPrice:
    offers = {category: product and default_offer(product) for category, product in parts.items()}
    counted = [offer.price_egp for offer in offers.values() if offer]
    return BuildPrice(
        total_egp=sum(counted) if counted else None,
        offers=offers,
        some_parts_unpriced=any(
            product and not offers[category] for category, product in parts.items()
        ),
    )


def default_offer(product: Product) -> Listing | None:
    """The cheapest Offer in stock. The Product must come from `find_parts`, with its Offers."""
    return min(
        (offer for offer in product.offers if offer.in_stock and offer.price_egp is not None),
        key=lambda offer: offer.price_egp,
        default=None,
    )
