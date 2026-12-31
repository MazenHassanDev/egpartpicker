"""Keeps a Build as it is, so that anyone with its link can open it."""

from django.db import transaction

from .builds import Chosen, Parts, each, find_parts
from .models import Category, SharedBuild, SharedPart


class CannotShare(Exception):
    """Says why a Build cannot be shared."""


@transaction.atomic
def share(chosen: Chosen) -> SharedBuild:
    """Refuses a Build that is empty, or whose link would show less than was chosen."""
    parts = find_parts(chosen)
    products = [product for product in each(parts) if product]
    if not products:
        raise CannotShare("There is nothing to share.")
    if len(products) < sum(1 for product_id in each(chosen) if product_id is not None):
        raise CannotShare("One of the Products no longer exists.")
    shared = SharedBuild.objects.create()
    SharedPart.objects.bulk_create(
        SharedPart(build=shared, product=product) for product in products
    )
    return shared


def shared_parts(shared: SharedBuild) -> Parts:
    chosen = {category.value: None for category in Category} | {Category.STORAGE.value: []}
    for part in shared.parts.select_related("product"):
        category = part.product.category
        if category == Category.STORAGE:
            chosen[category].append(part.product_id)
        else:
            chosen[category] = part.product_id
    return find_parts(chosen)
