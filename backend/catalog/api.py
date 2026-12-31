from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from django.shortcuts import get_object_or_404
from ninja import Field, Query, Router, Schema, Status
from ninja.errors import HttpError

from compatibility import CoolerType, Outcome, Reminder

from .builds import (
    Parts,
    each,
    evaluate,
    evaluate_each,
    find_parts,
    missing_categories,
    products_with_offers,
    reminders,
)
from .models import Category, Product, SharedBuild
from .pricing import price
from .sharing import share, shared_parts

router = Router()


class SocketedSpecs(Schema):
    socket: str | None

    @staticmethod
    def resolve_socket(product):
        return product.socket and product.socket.name


class CpuSpecs(SocketedSpecs):
    generation: str | None
    cores: int | None
    threads: int | None
    base_clock_mhz: int | None
    boost_clock_mhz: int | None
    tdp_watts: int | None
    integrated_graphics: bool | None
    cooler_included: bool | None

    @staticmethod
    def resolve_generation(product):
        return product.generation and product.generation.name


class MotherboardSpecs(SocketedSpecs):
    motherboard_chipset: str | None
    form_factor: str | None
    memory_type: str | None
    memory_slots: int | None
    max_memory_gb: int | None
    m2_slots: int | None
    sata_ports: int | None


class MemorySpecs(Schema):
    memory_type: str | None
    modules: int | None
    capacity_gb: int | None
    speed_mts: int | None
    cas_latency: int | None


class GraphicsCardSpecs(Schema):
    chipset: str | None
    memory_gb: int | None
    length_mm: int | None
    power_watts: int | None

    @staticmethod
    def resolve_chipset(product):
        return product.chipset and product.chipset.name


class StorageSpecs(Schema):
    storage_type: str | None
    connection: str | None
    capacity_gb: int | None


class PowerSupplySpecs(Schema):
    capacity_watts: int | None


class CaseSpecs(Schema):
    """A largest radiator of zero means that the case is known to hold none of that width."""

    largest_motherboard: str | None
    max_graphics_card_mm: int | None
    max_cooler_height_mm: int | None
    max_radiator_120_mm: int | None
    max_radiator_140_mm: int | None


class CoolerSpecs(Schema):
    """An air cooler has a height, and a liquid cooler a radiator size."""

    cooler_type: CoolerType | None
    sockets: list[str] | None
    height_mm: int | None
    radiator_mm: int | None

    @staticmethod
    def resolve_sockets(product):
        return [socket.name for socket in product.sockets.all()] or None


class VerdictOut(Schema):
    rule: str
    outcome: Outcome
    reason: str
    values: dict[str, str | None]


class CompatibilityOut(Schema):
    outcome: Outcome
    verdicts: list[VerdictOut]


class OfferOut(Schema):
    """One Retailer's price and stock, as they were at `checked_at`.

    `price_egp` is null when an out-of-stock Listing shows no real price. When `available` is
    false, recent crawls did not find its Listing: `in_stock` is false too, and `url` may be dead.
    """

    retailer: str = Field(alias="retailer.name")
    price_egp: Decimal | None
    available: bool
    in_stock: bool
    checked_at: datetime = Field(alias="last_checked_at")
    url: str


class ProductBase(Schema):
    id: int
    manufacturer: str
    name: str
    part_number: str
    # Those in stock first, then the cheapest. Unavailable ones are last.
    offers: list[OfferOut]
    # Only filled in when listing Products for a Build.
    compatibility: CompatibilityOut | None = None

    @staticmethod
    def resolve_specs(product):
        # Specs are columns on the Product itself; the API groups them.
        return product


class CpuOut(ProductBase):
    category: Literal["cpu"]
    specs: CpuSpecs


class MotherboardOut(ProductBase):
    category: Literal["motherboard"]
    specs: MotherboardSpecs


class MemoryOut(ProductBase):
    category: Literal["memory"]
    specs: MemorySpecs


class GraphicsCardOut(ProductBase):
    category: Literal["graphics_card"]
    specs: GraphicsCardSpecs


class StorageOut(ProductBase):
    category: Literal["storage"]
    specs: StorageSpecs


class PowerSupplyOut(ProductBase):
    category: Literal["power_supply"]
    specs: PowerSupplySpecs


class CaseOut(ProductBase):
    category: Literal["case"]
    specs: CaseSpecs


class CoolerOut(ProductBase):
    category: Literal["cooler"]
    specs: CoolerSpecs


ProductOut = Annotated[
    CpuOut
    | MotherboardOut
    | MemoryOut
    | GraphicsCardOut
    | StorageOut
    | PowerSupplyOut
    | CaseOut
    | CoolerOut,
    Field(discriminator="category"),
]


class ChosenParts(Schema):
    """The id of the Product chosen for each category of a Build.

    Repeat `storage` for each drive, including two of the same Product.
    """

    cpu: int | None = None
    motherboard: int | None = None
    memory: int | None = None
    graphics_card: int | None = None
    storage: list[int] = []
    power_supply: int | None = None
    case: int | None = None
    cooler: int | None = None


class PartsToShare(ChosenParts):
    # Anyone can share, so what one link stores has to end somewhere.
    storage: Annotated[list[int], Field(max_length=50)] = []


class PartsOut(Schema):
    cpu: CpuOut | None
    motherboard: MotherboardOut | None
    memory: MemoryOut | None
    graphics_card: GraphicsCardOut | None
    storage: list[StorageOut | None]
    power_supply: PowerSupplyOut | None
    case: CaseOut | None
    cooler: CoolerOut | None


class CountedOffers(Schema):
    cpu: OfferOut | None
    motherboard: OfferOut | None
    memory: OfferOut | None
    graphics_card: OfferOut | None
    storage: list[OfferOut | None]
    power_supply: OfferOut | None
    case: OfferOut | None
    cooler: OfferOut | None


class PriceOut(Schema):
    """What a Build costs, without delivery.

    `offers` holds the one counted for each part: its cheapest in stock. A part without one is
    null there and left out of `total_egp`, which is null when no part has a price.
    """

    total_egp: Decimal | None
    offers: CountedOffers
    some_parts_unpriced: bool


class BuildOut(Schema):
    parts: PartsOut
    compatibility: CompatibilityOut | None
    # What the Build seems to lack. It does not affect the Outcome.
    reminders: list[Reminder]
    # Categories still to choose from. A cooler or graphics card is left out when the CPU makes it
    # optional.
    missing: list[Category]
    price: PriceOut


class SharedBuildOut(Schema):
    id: str


@router.get("/products", response=list[ProductOut])
def list_products(
    request, category: Category, chosen: Query[ChosenParts], chipset: str | None = None
):
    """Every Product in a category. A spec that is null is not known.

    Given the parts of a Build, each Product says how it would do in that Build, leaving out
    problems that only concern other parts. It takes the place of the chosen Product of its
    category, but a storage drive is added to those chosen. `compatibility` is null when there is
    nothing to compare it with.

    `chipset` names a Chipset, to list only the graphics cards that share it.
    """
    products = products_with_offers(category)
    if chipset is not None:
        if category != Category.GRAPHICS_CARD:
            raise HttpError(422, "Only graphics cards have a Chipset.")
        products = products.filter(chipset__name=chipset)
    products = list(products)
    evaluations = evaluate_each(category, products, find_parts(chosen.dict()))
    for product, evaluation in zip(products, evaluations, strict=True):
        product.compatibility = evaluation
    return products


@router.get("/products/{int:product_id}", response=ProductOut)
def get_product(request, product_id: int):
    """One Product of any category. A spec that is null is not known."""
    category = get_object_or_404(Product, pk=product_id).category
    return products_with_offers(category).get(pk=product_id)


@router.get("/build", response=BuildOut)
def get_build(request, chosen: Query[ChosenParts]):
    """A Build's Products, whether they work together, and what they cost.

    `compatibility` is null until there are Products to compare. A part is null when none is
    chosen or the chosen Product no longer exists. Storage drives, and their Offers, are in the
    order they were asked for.
    """
    return describe(find_parts(chosen.dict()))


@router.post("/shared-builds", response={201: SharedBuildOut})
def share_build(request, chosen: PartsToShare):
    """Keeps a Build as it is now, under an id that is hard to guess.

    Refused when the Build is empty or one of its Products no longer exists.
    """
    ids = chosen.dict()
    parts = find_parts(ids)
    products = [product for product in each(parts) if product]
    if not products:
        raise HttpError(422, "There is nothing to share.")
    if len(products) < sum(1 for product_id in each(ids) if product_id is not None):
        raise HttpError(422, "One of the Products no longer exists.")
    return Status(201, share(parts))


@router.get("/shared-builds/{shared_id}", response=BuildOut)
def get_shared_build(request, shared_id: str):
    """The Products of a shared Build, which never change, at current prices."""
    return describe(shared_parts(get_object_or_404(SharedBuild, pk=shared_id)))


def describe(parts: Parts):
    """What `BuildOut` says about a Build."""
    return {
        "parts": parts,
        "compatibility": evaluate(parts),
        "reminders": reminders(parts),
        "missing": missing_categories(parts),
        "price": price(parts),
    }
