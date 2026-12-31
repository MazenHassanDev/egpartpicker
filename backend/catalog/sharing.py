"""Keeps a Build as it is, so that anyone with its link can open it."""

from django.db import transaction

from .builds import Parts, each, find_parts
from .models import Category, SharedBuild, SharedPart


@transaction.atomic
def share(parts: Parts) -> SharedBuild:
    shared = SharedBuild.objects.create()
    SharedPart.objects.bulk_create(
        SharedPart(build=shared, product=product) for product in each(parts) if product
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
