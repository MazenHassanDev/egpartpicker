"""Suggests which Products a Listing may be selling. None has any effect by itself.

`matching.py` decides which Listings are matched without the maintainer.
"""

import re
from collections import defaultdict
from itertools import pairwise
from typing import NamedTuple

from .models import Product

# How many Products to suggest, before adding any that are too close to these to leave out.
SHORT_LIST = 5
# What names one model, such as "7600X" or "B650M", but not a year such as "2024".
MODEL_NUMBER = re.compile(r"(?!20[12]\d$)[^\W\d_]*\d{3,}")
MODEL_NUMBER_WEIGHT = 3
# A word the title lacks counts for less than one it has, because many titles are short.
MISSING = 0.5
# What Retailers and manufacturers write differently, apart from a space within a model number.
SPELLINGS = [
    (re.compile(r"\b(rtx|gtx|rx)(?=\d)"), r"\1 "),  # RTX5070
    (re.compile(r"(?<=\d{4})(ti|xtx|xt|super)\b"), r" \1"),  # 5070Ti
    (re.compile(r"(?<=\d)\s+(?=(gb|tb)\b)"), ""),  # 32 GB
    (re.compile(r"\b(\d)\s*x\s*(?=\d+gb\b)"), r"\1x"),  # 2 x 16GB
    (re.compile(r"(?<=\d)\s*(mhz|mt/s)"), ""),  # 6000MHz
    (re.compile(r"\bwi-fi"), "wifi"),
]


class Likeness(NamedTuple):
    """How well a Product's name fits a Listing's title."""

    score: float
    # Prefers "5800X3D" to "5800X" when the title says "5800X 3D", which has both.
    letters_found: int


def add_suggestions(listings):
    """Sets each Listing's `suggestions` to its likely Products, best first."""
    listings = list(listings)
    products = defaultdict(list)
    for product in Product.objects.filter(category__in={listing.category for listing in listings}):
        name = words(f"{product.manufacturer} {product.name}")
        products[product.category].append((product, name))
    for listing in listings:
        listing.suggestions = likely_products(listing, products[listing.category])
    return listings


def likely_products(listing, products):
    """`products` are pairs of a Product and the words of its name."""
    title = words(listing.title)
    ranked = []
    for product, name in products:
        likeness = compare(name, title)
        identical = same_part_number(listing, product)
        if identical or likeness.score > 0:
            ranked.append(((identical, *likeness), product, set(name)))
    # Equally likely ones keep the catalog's order.
    ranked.sort(key=lambda entry: entry[0], reverse=True)

    shown, rest = ranked[:SHORT_LIST], ranked[SHORT_LIST:]
    for rank, product, name in rest:
        as_likely = rank[:2] >= shown[SHORT_LIST - 1][0][:2]  # However many letters were found.
        # One word apart, such as an OC version.
        is_version = any(len(name ^ other) <= 1 for _, _, other in shown[:SHORT_LIST])
        if as_likely or is_version:
            shown.append((rank, product, name))
    return [product for _, product, _ in shown]


def compare(name, title):
    """Counts a Product's words that the title has, less some for those it lacks.

    So an OC version is ahead when the title says OC and behind when it does not, but both are
    likely. What else the title says does not count, because Retailers add specs to it.
    """
    in_title = {*title, *joined(title)}
    title_models = {model_of(word) for word in in_title} - {None}
    # Two words of the name can be one in the title, such as "AK 400" and "AK400".
    found = {word for word in name if word in in_title}
    found |= {word for pair in pairwise(name) if "".join(pair) in in_title for word in pair}

    score = 0
    has_model = shares_model = False
    for word in set(name):
        model = model_of(word)
        weight = MODEL_NUMBER_WEIGHT if model else 1
        # When only a suffix differs, as in "7600" and "7600X", it counts neither way.
        is_version = model in title_models
        has_model |= bool(model)
        shares_model |= bool(model) and (word in found or is_version)
        if word in found:
            score += weight
        elif not is_version:
            score -= weight * MISSING
    if has_model and title_models and not shares_model:
        score = 0  # It is another model, however much of the rest is the same.
    return Likeness(score, sum(map(len, found)))


def model_of(word):
    """A model number without its suffix, or None for any other word."""
    return match[0] if (match := MODEL_NUMBER.match(word)) else None


def words(text):
    text = text.lower()
    for spelling, usual in SPELLINGS:
        text = spelling.sub(usual, text)
    return re.findall(r"[^\W_]+", text)


def joined(title):
    """Each two neighbouring words as one."""
    return map("".join, pairwise(title))


def mentions_part_number(title, product):
    part_number = re.escape(product.part_number.strip())
    return bool(re.search(rf"(?<!\w){part_number}(?!\w)", title, re.IGNORECASE))


def same_part_number(listing, product):
    given = listing.part_number.strip().lower()
    return bool(given) and given == product.part_number.strip().lower()
