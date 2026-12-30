"""Turns Products into what the compatibility engine judges."""

from dataclasses import replace

import compatibility

from .models import Category, Cpu, Motherboard, Product

# Everything the API shows and the engine needs, without a query per Product.
PRODUCTS = {
    Category.CPU: Cpu.objects.select_related("socket", "generation"),
    Category.MOTHERBOARD: Motherboard.objects.select_related("socket").prefetch_related(
        "bios_support__generation"
    ),
}


def find_parts(chosen: dict[str, int | None]) -> dict[str, Product | None]:
    """The chosen Product of each category. None if nothing is chosen or it no longer exists."""
    return {
        category: product_id and PRODUCTS[category].filter(pk=product_id).first()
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
    socket = product.socket and product.socket.name
    if isinstance(product, Cpu):
        generation = product.generation and product.generation.name
        return compatibility.Cpu(socket=socket, generation=generation)
    return compatibility.Motherboard(
        socket=socket,
        bios_support={
            support.generation.name: compatibility.BiosSupport(
                compatibility.BiosSupportLevel(support.level), support.minimum_version
            )
            for support in product.bios_support.all()
        },
    )
