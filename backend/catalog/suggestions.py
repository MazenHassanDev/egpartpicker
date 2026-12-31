"""Suggests which Products a Listing may be selling. Only the maintainer turns one into a Match."""

import re
from collections import defaultdict

from .models import Product

# How many Products to suggest. Ones as likely as the last are added, so none is hidden by chance.
SHORT_LIST = 5
# What names one model, such as "7600X" or "B650M", matters more than any other word.
MODEL_NUMBER = re.compile(r"[^\W\d_]*\d{3,}")
MODEL_NUMBER_WEIGHT = 3
# Retailers and manufacturers space these differently: "RTX5070 Ti", "RTX 5070Ti", "32 GB", "Wi-Fi".
SPELLINGS = [
    (re.compile(r"\b(rtx|gtx|rx)(?=\d)"), r"\1 "),
    (re.compile(r"(?<=\d{4})(ti|xtx|xt|super)\b"), r" \1"),
    (re.compile(r"(?<=\d)\s+(?=(gb|tb|mhz)\b)"), ""),
    (re.compile(r"\bwi-fi"), "wifi"),
]


def add_suggestions(listings):
    """Sets each Listing's `suggestions` to its likely Products, best first."""
    listings = list(listings)
    candidates = defaultdict(list)
    for product in Product.objects.filter(category__in={listing.category for listing in listings}):
        name = words(f"{product.manufacturer} {product.name}")
        candidates[product.category].append((product, name))
    for listing in listings:
        listing.suggestions = likely_products(listing, candidates[listing.category])
    return listings


def likely_products(listing, candidates):
    title = words(listing.title)
    part_number = normal(listing.part_number)
    ranked = []
    for product, name in candidates:
        identical = bool(part_number) and normal(product.part_number) == part_number
        score = likeness(name, title)
        if identical or score > 0:
            ranked.append(((identical, score), product))
    # Equally likely ones keep the catalog's order.
    ranked.sort(key=lambda entry: entry[0], reverse=True)
    if len(ranked) > SHORT_LIST:
        last = ranked[SHORT_LIST - 1][0]
        ranked = [entry for entry in ranked if entry[0] >= last]
    return [product for _, product in ranked]


def likeness(name, title):
    """Counts a Product's words that the title has, less those it lacks.

    So an OC version is ahead when the title says OC and behind when it does not, but both are
    likely. What else the title says does not count, because Retailers add specs to it.
    """
    title_models = {model_of(word) for word in title} - {None}
    score = 0
    for word in name:
        model = model_of(word)
        weight = MODEL_NUMBER_WEIGHT if model else 1
        if word in title:
            score += weight
        elif model not in title_models:
            score -= weight
        # Otherwise only a suffix differs, as in "7600" and "7600X". That counts neither way.
    return score


def model_of(word):
    """A model number without its suffix, or None for any other word."""
    return match[0] if (match := MODEL_NUMBER.match(word)) else None


def words(text):
    text = text.lower()
    for spelling, usual in SPELLINGS:
        text = spelling.sub(usual, text)
    return set(re.findall(r"[^\W_]+", text))


def normal(part_number):
    return part_number.strip().lower()
