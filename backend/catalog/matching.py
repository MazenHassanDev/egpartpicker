"""Matches a Listing by itself when it clearly sells one Product. Any doubt leaves it in the queue.

Much stricter than a Suggestion: it is better to ask the maintainer than to show a wrong price.
"""

import re
from collections import defaultdict

from django.db import transaction
from django.db.models import Exists, OuterRef, Q

from .models import Category, Listing, Product, ReviewDecision
from .suggestions import add_suggestions, model_of, same_part_number, words

# Where a Listing without a part number can be matched by its title. The maintainer agrees to each
# category separately, after a trial on real titles.
MATCHED_BY_TITLE = {Category.CPU}

# How one model is packaged. A Product whose name gives none of these is boxed.
BOXED = "box"
PACKAGING = {
    "box": BOXED,
    "boxed": BOXED,
    "tray": "tray",
    "oem": "oem",
    "mpk": "mpk",
    "multipack": "mpk",
}
WITHOUT_BOX = re.compile(r"\b(no|without)\s+(a\s+|the\s+)?box\b", re.IGNORECASE)
# What can follow a model without changing which one it is. After any other word, such as "X3D",
# "AC" or "D4", it may be another model. "DDR4" is not here, because some motherboards have a
# version for each memory type.
HARMLESS = re.compile(
    r"\d{1,2}|100|\d+(ghz|gb|tb|w|core|cores)|am\d|lga\d*|str5|socket|amd|intel|ryzen"
    r"|desktop|gaming|unlocked|processor|cpu|apu|motherboard|mainboard|m?atx|micro|mini|e?atx|m?itx"
    r"|graphics|card|vga|video|memory|ram|ssd|nvme|case|power|supply|psu|air|liquid|cooler|with"
)
# Words that make it another Product anywhere in the title, when the name lacks them. "Max" is not
# here for CPUs, because of "4.0 GHz Max Boost".
VERSIONS = r"wifi\w*|ax|oc|plus|ti|super|xtx?|ii|white|black|a?rgb"
DIFFERENCES = re.compile(rf"{VERSIONS}|pro|max|w|bundle|combo")
# For a CPU, also another CPU or a motherboard chipset.
CPU_DIFFERENCES = re.compile(r"pro|bundle|combo|\d{4,5}[xgftk]\w*|[abhxz]\d{3}[em]?")
ANOTHER_RYZEN = re.compile(r"\bryzen (?:\d|threadripper) (?:pro )?(?!\d000)(\d{4}\w*)")
AMD_PART_NUMBER = re.compile(r"\b100-\d{9}\w*", re.IGNORECASE)
# Without a part number to confirm the model, these leave doubt too: another version or packaging,
# its condition, or another thing for sale.
DOUBTFUL = re.compile(
    rf"{VERSIONS}|trays|bulk|multi|multipacks|without|only|open|used|renewed|refurbished"
    r"|pc|computer|laptop|motherboard|mainboard|rtx|gtx|ram|ssd|nvme|\d+tb|kit"
)
# "Radeon RX Vega" and "Wraith Stealth Cooler" only describe a CPU.
ANOTHER_PART = re.compile(r"\b(?:rx \d{4}|(?:cpu|processor|liquid|air) cooler)")
ANOTHER_INTEL = re.compile(r"\b(?:i[3579] (\d{4,5}\w*)|ultra \d (\d{3}\w*))")
# However AMD's is written, and those of older AMD CPUs and of Intel, whose Tray ones start with CM
# or AT.
ANY_PART_NUMBER = re.compile(r"\b(?:100\W?\d{9}|yd\d{4}|(?:bx|cm|at)80\d{3})\w*", re.IGNORECASE)
SEVERAL_THINGS = re.compile(r"\s\+\s")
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
        .exclude(Q(part_number="") & ~Q(category__in=MATCHED_BY_TITLE))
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
    if listing.part_number.strip():
        fitting = [product for product in products if same_part_number(listing, product)]
    elif listing.category in MATCHED_BY_TITLE:
        fitting = [product for product in products if title_settles(listing.title, product)]
    else:
        return None
    if len(fitting) != 1:
        return None
    [product] = fitting
    amd_numbers = AMD_PART_NUMBER.findall(listing.title)
    others = (other for other in products if other != product)
    if (
        names_same_model(listing.title, product)
        and not contradicts_packaging(listing.title, product)
        and all(given.lower() == product.part_number.lower() for given in amd_numbers)
        and not any(mentions_part_number(listing.title, other) for other in others)
    ):
        return product
    return None


def title_settles(title, product):
    """Whether the title alone is enough to tell that this is the Product, and which version."""
    if not names_same_model(title, product):
        return False
    found = exact_words(title)
    name = exact_words(product.name)
    maker = exact_words(product.manufacturer)
    text = " ".join(found)
    intel_models = {"".join(groups) for groups in ANOTHER_INTEL.findall(text)}
    numbers = {"".join(words(given)) for given in ANY_PART_NUMBER.findall(title)}
    return (
        # A title that does not say how it is packaged means a boxed one here.
        (packaging(title) or {BOXED}) == (packaging(product.name) or {BOXED})
        # Otherwise it may be for the CPU, as in "Cooler for AMD Ryzen 5 5600".
        and set(found[: found.index(name[0])]) <= set(maker)
        and not any(DOUBTFUL.fullmatch(word) for word in set(found) - {*name, *maker})
        and not ANOTHER_PART.search(text)
        and intel_models <= set(name)
        and numbers <= {"".join(words(product.part_number))}
    )


def names_same_model(title, product):
    """Whether the title has every word of the name, and nothing that suggests another model."""
    found = exact_words(title)
    name = [word for word in exact_words(product.name) if word not in PACKAGING]
    if not name or not set(name) <= set(found) or SEVERAL_THINGS.search(title):
        return False
    is_cpu = product.category == Category.CPU
    if is_cpu and not names_one_cpu(" ".join(found), name):
        return False

    known = {*name, *exact_words(product.manufacturer), *PACKAGING}
    # Where the title first has each word of the name, and so names the model.
    after_name = [found[place] for word in name if (place := found.index(word) + 1) < len(found)]
    if any(word not in known and not HARMLESS.fullmatch(word) for word in after_name):
        return False

    models = {model for word in name if (model := model_of(word))}
    differences = CPU_DIFFERENCES if is_cpu else DIFFERENCES
    for word in set(found) - known:
        # Beside "H610M-S", "H610" is only the motherboard chipset. Beside "5600X", "5600" is a CPU.
        is_other_version = model_of(word) in models and (is_cpu or word not in models)
        if is_other_version or differences.fullmatch(word):
            return False
    return True


def names_one_cpu(title, name):
    # As one phrase, or "DDR5-5600" in a long title would pass for a "Ryzen 5 5600".
    has_name = f" {' '.join(name)} " in f" {title} "
    return has_name and set(ANOTHER_RYZEN.findall(title)) <= set(name)


def contradicts_packaging(title, product):
    """A title that does not say how it is packaged contradicts nothing."""
    return bool(packaging(title) - (packaging(product.name) or {BOXED}))


def packaging(text):
    text = WITHOUT_BOX.sub("tray", text)
    return {PACKAGING[word] for word in words(text) if word in PACKAGING}


def mentions_part_number(title, product):
    part_number = re.escape(product.part_number.strip())
    return bool(re.search(rf"(?<!\w){part_number}(?!\w)", title, re.IGNORECASE))


def exact_words(text):
    return words(SPACED_3D.sub("x", text))
