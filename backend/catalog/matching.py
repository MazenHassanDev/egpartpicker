"""Matches a Listing by itself when it clearly sells one Product. Any doubt leaves it in the queue.

Much stricter than a Suggestion: it is better to ask the maintainer than to show a wrong price.
"""

import re
from collections import defaultdict

from django.db import transaction
from django.db.models import Exists, OuterRef, Q

from . import coolers
from .cards import (
    address_names_another_version,
    describes_another_version,
    mentions_another_card,
    names_same_card,
)
from .cases import describes_another_case, names_same_case
from .drives import names_same_drive
from .kits import may_be_expo_version, names_same_kit
from .models import Category, Listing, Product, ReviewDecision
from .power_supplies import could_be_another, has_code, names_same_supply
from .suggestions import (
    add_suggestions,
    mentions_part_number,
    model_of,
    same_part_number,
    words,
)

# Where a Listing without a part number can be matched by its title. The maintainer agrees to each
# category separately, after a trial on real titles.
MATCHED_BY_TITLE = {
    Category.CPU,
    Category.MOTHERBOARD,
    Category.MEMORY,
    Category.GRAPHICS_CARD,
    Category.STORAGE,
    Category.POWER_SUPPLY,
    Category.CASE,
    Category.COOLER,
}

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
# The model of a motherboard ends at the first of these, and the rest of the title describes it.
# "DDR4" is not here, because some have a version for each memory type.
AFTER_BOARD = re.compile(
    r"amd|intel|am\d|lga\d*|str5|socket|motherboard|mainboard|[em]?atx|m?itx|micro|mini|chipset"
    r"|supports?|with|for|and"
)
SEPARATOR = re.compile(r"\s[-/]\s|[–—|,;:]")
# Retailers and manufacturers write "WIFI7" as "WiFi 7" and "WF7" too.
BOARD_WIFI = re.compile(
    r"\b(?:wi[- ]?fi|wireless|wf(?=\s?\d))(?:\s(?=\d\w?\b))?|\b802\.11(?=a)", re.IGNORECASE
)
OTHER_HYPHENS = str.maketrans("\u2010\u2011", "--")
BOARD_SIZE = re.compile(r"\b([me])-(?=[ai]tx\b)", re.IGNORECASE)  # M-ATX
HAS_WIFI = re.compile(r"wifi\w*|ax|ac")
# In the description, these still mean another version. "II" and "OC" do not, because of "AI
# Cooling II" and "DDR5-8000 (OC)".
OTHER_BOARD = re.compile(r"white|dark|ice|csm|neo|btf|hatsune|pz|argb|w|[rv]\d")
X3D_BOARD = re.compile(r"\bx3d\b(?! (?:turbo|processors?|cpus?|ready|series))")
NOT_ONLY_A_BOARD = re.compile(
    r"\b(?:bundle|combo|kit|used|second hand|renewed|refurbished|open box|only|laptop|computer"
    r"|(?:gaming|desktop) pc|rtx|gtx|rx \d{4}|\d+tb|with \d+ ?gb|\d+ ?gb (?:ddr\d )?(?:ram|memory)"
    r"|ryzen (?:\d )?(?:pro )?(?!\d000)\d{4}\w*)\b"
)
MOTHERBOARD_CHIPSET = re.compile(r"[abhqxz]\d{3}[a-z]{0,2}")
BOARD_PART_NUMBER = re.compile(
    r"\b(?:90MB\w{4}-\w+|(?:911-)?7[0-9A-F]{3}-\d{2}\w{1,2})\b", re.IGNORECASE
)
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
    for product in Product.objects.filter(
        category__in={listing.category for listing in listings}
    ).select_related("storage", "case", "cooler"):
        products[product.category].append(product)

    matches = [
        (listing, product)
        for listing in listings
        if (listing.part_number.strip() or listing.category in MATCHED_BY_TITLE)
        and (product := product_sold(listing, products[listing.category]))
    ]
    add_suggestions(listing for listing, _ in matches)
    for listing, product in matches:
        listing.decide(product=product, suggestions=listing.suggestions, automatic=True)
    return len(matches)


def product_sold(listing, products):
    """The one Product that the Listing clearly sells, or None. `products` are its category's.

    Without a part number it goes by the title, even if that is not turned on for the category.
    """
    if listing.part_number.strip():
        fitting = [product for product in products if same_part_number(listing, product)]
    else:
        fitting = [product for product in products if title_settles(listing.title, product)]
        if listing.category == Category.POWER_SUPPLY:
            # Several can be sold under one name, and a code in the title tells which.
            coded = [product for product in fitting if has_code(listing.title, product)]
            fitting = coded or fitting
        if listing.category == Category.COOLER:
            # A title in black can fit both the model named so and the one without a colour.
            fitting = [
                product
                for product in fitting
                if not coolers.could_be_another(listing.title, product, products)
            ]
    if len(fitting) != 1:
        return None
    [product] = fitting
    amd_numbers = AMD_PART_NUMBER.findall(listing.title)
    name = set(words(product.name))
    others = [other for other in products if other != product]
    if product.category == Category.MOTHERBOARD and describes_another_wifi(
        listing.title, product, others
    ):
        return None
    if product.category == Category.MEMORY:
        # Its own rules settle everything except what depends on the other Products.
        has_part_number = bool(listing.part_number.strip())
        if names_same_kit(listing.title, product, has_part_number) and not may_be_expo_version(
            listing.title, product, others, has_part_number
        ):
            return product
        return None
    if product.category == Category.GRAPHICS_CARD:
        if (
            names_same_card(listing.title, product)
            and not mentions_another_card(listing.title, product, others)
            and not address_names_another_version(listing.url, listing.title)
            and not describes_another_version(listing.title, product, others)
        ):
            return product
        return None
    if product.category == Category.STORAGE:
        # Its own rules settle everything. The Retailer's part number does not excuse anything.
        return product if names_same_drive(listing.title, product.storage) else None
    if product.category == Category.CASE:
        if names_same_case(listing.title, product.case) and not describes_another_case(
            listing.title, product, others
        ):
            return product
        return None
    if product.category == Category.POWER_SUPPLY:
        if names_same_supply(listing.title, product) and not could_be_another(
            listing.title, product, others
        ):
            return product
        return None
    if product.category == Category.COOLER:
        if coolers.names_same_cooler(listing.title, product) and not coolers.could_be_another(
            listing.title, product, others
        ):
            return product
        return None
    # Gigabyte's part numbers are names, so "B550M DS3H" is also in that of a "B550M DS3H AC".
    others = [other for other in others if not set(words(other.part_number)) <= name]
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
    if product.category == Category.MEMORY:
        return names_same_kit(title, product)
    if product.category == Category.GRAPHICS_CARD:
        return names_same_card(title, product)
    if product.category == Category.STORAGE:
        return names_same_drive(title, product.storage)
    if product.category == Category.CASE:
        return names_same_case(title, product.case)
    if product.category == Category.POWER_SUPPLY:
        return names_same_supply(title, product)
    if product.category == Category.COOLER:
        return coolers.names_same_cooler(title, product)
    if not names_same_model(title, product):
        return False
    if product.category == Category.MOTHERBOARD:
        return True  # Its own rules settle the version too.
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
    if product.category == Category.MOTHERBOARD:
        return names_same_board(title, product)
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


def names_same_board(title, product):
    """Whether the title starts with exactly this model, and what follows does not contradict it.

    Motherboards differ by one word, such as "WIFI7" or "ICE", and their titles go on to describe
    them in words that are also versions. So only the start of the title says which one it is.
    """
    name = board_name(product)
    maker = exact_words(product.manufacturer)
    model, description = split_board_title(title)
    if model[: len(maker)] != maker or set(model[len(maker) :]) != name:
        return False

    text = " ".join(description)
    wifi = {word for word in description if HAS_WIFI.fullmatch(word)}
    if "w" in name:
        name.add("white")
    motherboard_chipsets = {model_of(word) for word in name if MOTHERBOARD_CHIPSET.fullmatch(word)}
    numbers = BOARD_PART_NUMBER.findall(title)
    return not (
        SEVERAL_THINGS.search(title)
        or NOT_ONLY_A_BOARD.search(text)
        or ("x3d" not in name and X3D_BOARD.search(text))
        or any(OTHER_BOARD.fullmatch(word) for word in set(description) - name)
        or (wifi and not any(HAS_WIFI.fullmatch(word) for word in name))
        or contradicts_wifi(wifi, name)
        # The name of its motherboard chipset is not another board, but "B650M" beside "B650" is.
        or any(
            MOTHERBOARD_CHIPSET.fullmatch(word)
            and (word not in name and word not in motherboard_chipsets)
            for word in description
        )
        or any(number.lower() != product.part_number.lower() for number in numbers)
    )


def board_name(product):
    return set(exact_words(BOARD_WIFI.sub("wifi", product.name)))


def contradicts_wifi(wifi, name):
    """Whether the name says which Wi-Fi the board has, and the description only says others."""
    named = {word for word in name if re.fullmatch(r"wifi\d\w*", word)}
    described = {word for word in wifi if re.fullmatch(r"wifi\d\w*", word)}
    return bool(named and described and not named & described)


def describes_another_wifi(title, product, others):
    """Whether its description gives the Wi-Fi that another version is named after.

    "WIFI" in a name can be any, so "WIFI – Wi-Fi 7" is a doubt only if there is also a "WIFI7".
    """
    _, description = split_board_title(title)
    name = board_name(product)
    without_wifi = {word for word in name if not word.startswith("wifi")}
    names = [board_name(other) for other in others]
    return any(
        without_wifi | {word} in names
        for word in set(description) - name
        if word.startswith("wifi")
    )


def split_board_title(title):
    """The words that name the model, and those that describe it."""
    title = BOARD_WIFI.sub("wifi", title.translate(OTHER_HYPHENS))
    title = re.sub(r"\bw/\s", "with ", title, flags=re.IGNORECASE)
    title = BOARD_SIZE.sub(r"\1", title)
    start = SEPARATOR.split(title, maxsplit=1)[0]
    model, found = [], exact_words(title)
    for word in exact_words(start):
        if AFTER_BOARD.fullmatch(word):
            break
        model.append(word)
    description = found[len(model) :]
    # Every AM5 board has DDR5 and every AM4 one DDR4, so there it does not name a version.
    for socket, memory in (("am4", "ddr4"), ("am5", "ddr5")):
        if socket in description and memory in model:
            model.remove(memory)
    return model, description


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


def exact_words(text):
    return words(SPACED_3D.sub("x", text))
