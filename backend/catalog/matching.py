"""Matches a Listing by itself when it clearly sells one Product. Any doubt leaves it in the queue.

Much stricter than a Suggestion: it is better to ask the maintainer than to show a wrong price.
"""

import re
from collections import defaultdict

from django.db import transaction
from django.db.models import Exists, OuterRef

from .models import Category, Listing, Product, ReviewDecision
from .suggestions import add_suggestions, model_of, same_part_number, words

# How one model is packaged. A Product whose name gives none of these is boxed.
BOXED = "box"
PACKAGING = {"box": BOXED, "boxed": BOXED, "tray": "tray", "mpk": "mpk", "multipack": "mpk"}
# Words that make it another Product when only the title has them. Retailers also add many that
# do not, such as specs. "Max" is not here for CPUs, because of "4.0 GHz Max Boost".
DIFFERENCES = re.compile(
    r"wifi\w*|ax|oc|pro|max|plus|ti|super|xtx?|ii|white|black|w|a?rgb|bundle|combo"
)
CPU_DIFFERENCES = re.compile(r"pro|bundle|combo")
SPACED_3D = re.compile(r"(?<=\d{4})\s*x\s+(?=3d)", re.IGNORECASE)  # 5800X 3D


@transaction.atomic
def match_automatically():
    """Matches every Listing that meets the rules, and returns how many.

    It never looks again at one that anybody, or this, has decided about.
    """
    decided = ReviewDecision.objects.filter(listing=OuterRef("pk"))
    listings = list(
        Listing.objects.awaiting_review()
        .filter(~Exists(decided))
        .exclude(part_number="")
        .order_by("pk")
        # So that a decision made by the maintainer at the same time is not replaced.
        .select_for_update(of=("self",))
    )
    products = defaultdict(list)
    for product in Product.objects.filter(category__in={listing.category for listing in listings}):
        products[product.category].append(product)

    matches = [
        (listing, product)
        for listing in listings
        if (product := product_sold(listing, products[listing.category]))
    ]
    add_suggestions(listing for listing, _ in matches)
    for listing, product in matches:
        listing.decide(product=product, suggestions=listing.suggestions, automatic=True)
    return len(matches)


def product_sold(listing, products):
    """The one Product that the Listing clearly sells, or None. `products` are its category's."""
    identical = [product for product in products if same_part_number(listing, product)]
    if len(identical) != 1:
        return None
    [product] = identical
    others = (other for other in products if other != product)
    if (
        names_same_model(listing.title, product)
        and not contradicts_packaging(listing.title, product)
        and not any(mentions_part_number(listing.title, other) for other in others)
    ):
        return product
    return None


def names_same_model(title, product):
    """Whether the title has every word of the name, and none that makes it another model."""
    title = exact_words(title)
    name = [word for word in exact_words(product.name) if word not in PACKAGING]
    if not name or not set(name) <= set(title):
        return False

    is_cpu = product.category == Category.CPU
    # As one phrase, or "DDR5-5600" in a long title would pass for a "Ryzen 5 5600".
    if is_cpu and f" {' '.join(name)} " not in f" {' '.join(title)} ":
        return False

    models = {model for word in name if (model := model_of(word))}
    differences = CPU_DIFFERENCES if is_cpu else DIFFERENCES
    known = {*name, *exact_words(product.manufacturer)}
    for before, word in zip(["", *title], title, strict=False):
        if word in known:
            continue
        # Beside "H610M-S", "H610" is only the motherboard chipset. Beside "5600X", "5600" is a CPU.
        is_other_version = model_of(word) in models and (is_cpu or word not in models)
        # Such as "7700 X" or "B650M-A".
        is_suffix = before in name and model_of(before) and word.isalpha() and len(word) <= 2
        if is_other_version or is_suffix or differences.fullmatch(word):
            return False
    return True


def contradicts_packaging(title, product):
    """A title that does not say how it is packaged contradicts nothing."""
    return bool(packaging(title) - (packaging(product.name) or {BOXED}))


def packaging(text):
    return {PACKAGING[word] for word in words(text) if word in PACKAGING}


def mentions_part_number(title, product):
    part_number = re.escape(product.part_number.strip())
    return bool(re.search(rf"(?<!\w){part_number}(?!\w)", title, re.IGNORECASE))


def exact_words(text):
    return words(SPACED_3D.sub("x", text))
