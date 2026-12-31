"""Loads Products with their Offers, and turns them into what the compatibility engine judges."""

from dataclasses import replace

from django.conf import settings
from django.db.models import Prefetch

import compatibility

from .models import (
    Case,
    Category,
    Cooler,
    Cpu,
    GraphicsCard,
    Listing,
    Memory,
    Motherboard,
    PowerSupply,
    Product,
    Storage,
)

# The ids of a Build's Products, arranged as Parts are.
type Chosen = dict[str, int | None | list[int]]

# A Build's Products by category: one, or None, except that storage drives are a list. None means
# that nothing is chosen or that the chosen Product no longer exists.
type Parts = dict[str, Product | None | list[Product | None]]

# What the engine needs and the API shows apart from Offers, without a query per Product.
PRODUCTS = {
    Category.CPU: Cpu.objects.select_related("socket", "generation"),
    Category.MOTHERBOARD: Motherboard.objects.select_related("socket").prefetch_related(
        "bios_support__generation"
    ),
    Category.MEMORY: Memory.objects.all(),
    Category.GRAPHICS_CARD: GraphicsCard.objects.select_related("chipset"),
    Category.STORAGE: Storage.objects.all(),
    Category.POWER_SUPPLY: PowerSupply.objects.all(),
    Category.CASE: Case.objects.all(),
    Category.COOLER: Cooler.objects.prefetch_related("sockets"),
}


def products_with_offers(category: Category):
    offers = Prefetch("listings", queryset=Listing.objects.offers(), to_attr="offers")
    return PRODUCTS[category].prefetch_related(offers)


def find_parts(chosen: Chosen) -> Parts:
    """The chosen Products. Each storage drive keeps its place, even if it no longer exists."""
    parts = {}
    for category, choice in chosen.items():
        ids = choice if isinstance(choice, list) else [choice]
        found = {
            product.pk: product for product in products_with_offers(category).filter(pk__in=ids)
        }
        products = [found.get(product_id) for product_id in ids]
        parts[category] = products if isinstance(choice, list) else products[0]
    return parts


def each(by_category):
    """What there is for each part, or None, in one row. Takes Parts or anything arranged so."""
    for chosen in by_category.values():
        yield from chosen if isinstance(chosen, list) else [chosen]


def evaluate(parts: Parts) -> compatibility.Evaluation | None:
    return compatibility.evaluate(_build(parts), settings.COMPATIBILITY_LIMITS)


def reminders(parts: Parts) -> list[compatibility.Reminder]:
    return compatibility.reminders(_build(parts))


def missing_categories(parts: Parts) -> list[Category]:
    return [Category(part) for part in compatibility.missing_parts(_build(parts))]


def evaluate_each(
    category: Category, products: list[Product], parts: Parts
) -> list[compatibility.Evaluation | None]:
    """How each Product would do in the Build, without problems that only concern other parts.

    It takes the place of any other of its category, except that a storage drive is one more.
    """
    build = _build(parts)
    return [
        compatibility.evaluate(
            _with(build, category, _part(product)),
            settings.COMPATIBILITY_LIMITS,
            about=category.value,
        )
        for product in products
    ]


def _with(build, category, part):
    if category == Category.STORAGE:
        return compatibility.with_another_drive(build, part)
    return replace(build, **{category.value: part})


def _build(parts):
    return compatibility.Build(
        **{
            category: [_part(product) for product in chosen if product]
            if isinstance(chosen, list)
            else chosen and _part(chosen)
            for category, chosen in parts.items()
        }
    )


def _part(product):
    return PARTS[product.category](product)


def _cpu(product):
    return compatibility.Cpu(
        socket=product.socket and product.socket.name,
        generation=product.generation and product.generation.name,
        tdp_watts=product.tdp_watts,
        integrated_graphics=product.integrated_graphics,
        cooler_included=product.cooler_included,
    )


def _motherboard(product):
    return compatibility.Motherboard(
        socket=product.socket and product.socket.name,
        form_factor=product.form_factor and compatibility.FormFactor(product.form_factor),
        bios_support={
            support.generation.name: compatibility.BiosSupport(
                compatibility.BiosSupportLevel(support.level), support.minimum_version
            )
            for support in product.bios_support.all()
        },
        memory_type=product.memory_type,
        memory_slots=product.memory_slots,
        max_memory_gb=product.max_memory_gb,
        m2_slots=product.m2_slots,
        sata_ports=product.sata_ports,
    )


def _memory(product):
    return compatibility.Memory(
        memory_type=product.memory_type,
        modules=product.modules,
        capacity_gb=product.capacity_gb,
    )


def _graphics_card(product):
    return compatibility.GraphicsCard(length_mm=product.length_mm, power_watts=product.power_watts)


def _storage(product):
    connection = product.connection and compatibility.StorageConnection(product.connection)
    return compatibility.Storage(connection=connection)


def _power_supply(product):
    return compatibility.PowerSupply(capacity_watts=product.capacity_watts)


def _case(product):
    return compatibility.Case(
        largest_motherboard=product.largest_motherboard
        and compatibility.FormFactor(product.largest_motherboard),
        max_graphics_card_mm=product.max_graphics_card_mm,
        max_cooler_height_mm=product.max_cooler_height_mm,
        max_radiator_120_mm=product.max_radiator_120_mm,
        max_radiator_140_mm=product.max_radiator_140_mm,
    )


def _cooler(product):
    return compatibility.Cooler(
        # None recorded means not known, rather than that it supports none.
        sockets={socket.name for socket in product.sockets.all()} or None,
        cooler_type=product.cooler_type and compatibility.CoolerType(product.cooler_type),
        height_mm=product.height_mm,
        radiator_mm=product.radiator_mm,
    )


PARTS = {
    Category.CPU: _cpu,
    Category.MOTHERBOARD: _motherboard,
    Category.MEMORY: _memory,
    Category.GRAPHICS_CARD: _graphics_card,
    Category.STORAGE: _storage,
    Category.POWER_SUPPLY: _power_supply,
    Category.CASE: _case,
    Category.COOLER: _cooler,
}
