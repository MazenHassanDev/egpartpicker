"""Loads Products with their Offers, and turns them into what the compatibility engine judges."""

from dataclasses import replace

from django.db.models import Prefetch

import compatibility

from .models import Category, Cpu, Listing, Motherboard, Product

# What the engine needs and the API shows apart from Offers, without a query per Product.
PRODUCTS = {
    Category.CPU: Cpu.objects.select_related("socket", "generation"),
    Category.MOTHERBOARD: Motherboard.objects.select_related("socket").prefetch_related(
        "bios_support__generation"
    ),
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


def evaluate_each(
    category: Category, products: list[Product], parts: dict[str, Product | None]
) -> list[compatibility.Evaluation | None]:
    """How each Product would do in the Build, in place of any other of its category."""
    build = _build(parts)
    return [
        compatibility.evaluate(replace(build, **{category.value: _part(product)}))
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
    )


def _motherboard(product):
    return compatibility.Motherboard(
        socket=product.socket and product.socket.name,
        bios_support={
            support.generation.name: compatibility.BiosSupport(
                compatibility.BiosSupportLevel(support.level), support.minimum_version
            )
            for support in product.bios_support.all()
        },
    )


PARTS = {Category.CPU: _cpu, Category.MOTHERBOARD: _motherboard}
