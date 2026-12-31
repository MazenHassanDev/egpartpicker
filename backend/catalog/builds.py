"""Loads Products with their Offers, and turns them into what the compatibility engine judges."""

from dataclasses import replace

from django.db.models import Prefetch

import compatibility

from .models import Case, Category, Cooler, Cpu, Listing, Motherboard, Product

# What the engine needs and the API shows apart from Offers, without a query per Product.
PRODUCTS = {
    Category.CPU: Cpu.objects.select_related("socket", "generation"),
    Category.MOTHERBOARD: Motherboard.objects.select_related("socket").prefetch_related(
        "bios_support__generation"
    ),
    Category.CASE: Case.objects.all(),
    Category.COOLER: Cooler.objects.prefetch_related("sockets"),
}


def products_with_offers(category: Category):
    offers = Prefetch("listings", queryset=Listing.objects.offers(), to_attr="offers")
    return PRODUCTS[category].prefetch_related(offers)


def find_parts(chosen: dict[str, int | None]) -> dict[str, Product | None]:
    """The chosen Product of each category. None if nothing is chosen or it no longer exists."""
    return {
        category: products_with_offers(category).filter(pk=product_id).first()
        if product_id is not None
        else None
        for category, product_id in chosen.items()
    }


def evaluate(parts: dict[str, Product | None]) -> compatibility.Evaluation | None:
    return compatibility.evaluate(_build(parts))


def reminders(parts: dict[str, Product | None]) -> list[compatibility.Reminder]:
    return compatibility.reminders(_build(parts))


def evaluate_each(
    category: Category, products: list[Product], parts: dict[str, Product | None]
) -> list[compatibility.Evaluation | None]:
    """How each Product would do in the Build, in place of any other of its category.

    Problems between the Build's other parts are left out.
    """
    build = _build(parts)
    return [
        compatibility.evaluate(
            replace(build, **{category.value: _part(product)}), involving=category.value
        )
        for product in products
    ]


def _build(parts):
    return compatibility.Build(
        **{category: product and _part(product) for category, product in parts.items()}
    )


def _part(product):
    return PARTS[product.category](product)


def _cpu(product):
    return compatibility.Cpu(
        socket=product.socket and product.socket.name,
        generation=product.generation and product.generation.name,
        cooler_included=product.cooler_included,
    )


def _motherboard(product):
    return compatibility.Motherboard(
        socket=product.socket and product.socket.name,
        form_factor=_known(compatibility.FormFactor, product.form_factor),
        bios_support={
            support.generation.name: compatibility.BiosSupport(
                compatibility.BiosSupportLevel(support.level), support.minimum_version
            )
            for support in product.bios_support.all()
        },
    )


def _case(product):
    return compatibility.Case(
        largest_motherboard=_known(compatibility.FormFactor, product.largest_motherboard),
        max_cooler_height_mm=product.max_cooler_height_mm,
        max_radiator_120_mm=product.max_radiator_120_mm,
        max_radiator_140_mm=product.max_radiator_140_mm,
    )


def _cooler(product):
    return compatibility.Cooler(
        # None recorded means not known, rather than that it supports none.
        sockets={socket.name for socket in product.sockets.all()} or None,
        cooler_type=_known(compatibility.CoolerType, product.cooler_type),
        height_mm=product.height_mm,
        radiator_mm=product.radiator_mm,
    )


def _known(kind, value):
    return None if value is None else kind(value)


PARTS = {
    Category.CPU: _cpu,
    Category.MOTHERBOARD: _motherboard,
    Category.CASE: _case,
    Category.COOLER: _cooler,
}
