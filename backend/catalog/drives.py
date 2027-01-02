"""Tells from a Listing's title whether it is a particular storage drive. Any doubt means it is not.

Drives of one model differ only in capacity, or in having a heatsink, so the Product's name has
both, such as "Black SN850X 1TB with Heatsink". An SSD and a hard drive can share a name, such as
"Blue 1TB", so the title may not say it is the other kind. The title has to start with the
manufacturer and exactly the model in the name, and nothing further on may suggest another drive.
"""

import re

from .kits import LETTER_BESIDE_DIGIT, simplified
from .models import StorageConnection, StorageType
from .suggestions import words

SPELLINGS = [
    (re.compile("[\u2010\u2011]"), "-"),  # Other hyphens.
    (re.compile(r"\bwestern digital\b"), "wd"),
    (re.compile(r"\bultra[- ]fast\b"), "fast"),
]
# However it is said, so that neither it nor its absence is part of the model.
NO_HEATSINK = re.compile(
    r"\b(?:no|non|without|w/o|excluding|excludes|(?:does not|doesn['’]t) (?:include|have))[\s-]+"
    r"(?:an?\s+|any\s+|the\s+)?heat[\s-]?sinks?\b"
    r"|\bheat[\s-]?sinks?(?:\s+(?:is\s+)?not\s+included\b|\s*:\s*no\b|[\s-]?less\b)"
)
HEATSINK = re.compile(r"\bheat[\s-]?sinks?\b")
# These leave it open whether the drive has one. "HS-SSD" starts a part number.
UNCLEAR_HEATSINK = re.compile(
    r"\bheat[\s-]?spreaders?\b|\bhs\b(?!-)"
    r"|\bheat[\s-]?sinks?[\s-]+(?:compatible|ready|friendly|support\w*)\b"
    r"|\b(?:motherboard|mainboard|your)(?:'s)?\s+(?:m\.?2\s+)?heat[\s-]?sinks?\b"
)
# Beside a heatsink that is mentioned, these leave it open too, such as "sold separately".
MAYBE_HEATSINK = re.compile(
    r"\b(?:option\w*|separate\w*|not|without|w/o|exclud\w*|n/a|none|available|extra)\b|n['’]t\b"
)
# Not a speed such as "6Gb/s", a yearly workload such as "550TB/yr", or the size of a cache.
CAPACITY = re.compile(r"\b(\d+)\s*([gt]b)\b(?!/)(?!\s*(?:lp)?(?:ddr\d\w*|dram|cache|slc))")
SSD = re.compile(r"\b(?:ssds?|solid[\s-]state|nvme)\b")
HDD = re.compile(r"\bhdds?\b|rpm\b|\bhard[\s-]dis[ck]\b")
# Some call an SSD a "Solid State Hard Drive", so this alone does not settle it.
MAYBE_HDD = re.compile(r"\bhard[\s-]drives?\b")
M2 = re.compile(r"\bm\.?2\b")
NVME = re.compile(r"\b(?:nvme|pcie|pcle)\b")
SATA = re.compile(r"\bsata\b")
TWO_AND_A_HALF = re.compile(r"\b2\.5(?:[\s-]*inch\b|\")|\b2\.5(?=\s+sata\b)")
# How a drive connects. Removed before reading the model, or "Gen4x4" and "2.5" would be in it.
CONNECTION = re.compile(
    r"\b(?:pcie|pcle)(?:\s*(?:gen)?\s?\d(?:\.\d)?(?:\s?x\s?\d)?)?(?!\w)"
    r"|\bnvme(?:\s*\d\.\d)?\b|\bm\.?2(?:\s*2280)?\b|\b2280\b|\bsata(?:\s*(?:iii|ii|3))?\b"
    r"|\b\d\s?gb/s|" + TWO_AND_A_HALF.pattern
)
# What can stand beside the model without changing which drive it is.
HARMLESS = re.compile(
    r"ssd|hdd|internal|solid|state|hard|drive|disk|desktop|gaming|nas|enterprise|surveillance"
    r"|data|center|with|for|ps5"
)
# Anywhere in the title, these mean another drive if the name lacks them.
VERSION = re.compile(r"pro|plus|evo|qvo|max|lite|elite|ultra|se|tray|bulk|oem|frozr")
NOT_ONE_DRIVE = re.compile(
    r"\b(?:portable|external|enclosure|adapter|cable|used|second[\s-]hand|renewed|refurb\w*"
    r"|recertified|pulled|pre[\s-]?owned|like[\s-]new|open[\s-]box|bundle|combo"
    r"|pack of \d|\d[\s-]?pack|laptop|usb|sas|msata)\b"
    r"|\s\+\s"
)
# Where a title stops naming the drive and starts to describe it.
SEPARATOR = re.compile(r"\s[-/]\s|[–—|,;:(]")
# Shorter than this, the start of a part number says too little.
PART_NUMBER_START = 8


def names_same_drive(title, product):
    """Whether the title names this model and capacity, and nothing suggests another drive."""
    text, name = normalised(title), normalised(product.name)
    if NOT_ONE_DRIVE.search(text) or contradicts_connection(text, product.connection):
        return False
    if contradicts_type(text, product.storage_type):
        return False
    if unclear_heatsink(text) or has_heatsink(text) != has_heatsink(name):
        return False
    if not capacities(name) or capacities(text) != capacities(name):
        return False
    # WAVE(P) is one name, not the start of a description.
    text = re.sub(r"\((\w)\)", r" \1", text)
    numbers = title_part_numbers(text)
    if not all(may_be_part_number(number, product.part_number) for number in numbers):
        return False

    model = model_words(name)
    # A name can hold a word that describes any drive, and the title need not repeat it.
    name_words = {word for word in model if not HARMLESS.fullmatch(word)}
    if any(VERSION.fullmatch(word) for word in set(model_words(text)) - set(model)):
        return False
    maker = words(normalised(product.manufacturer))
    start = model_words(SEPARATOR.split(text, maxsplit=1)[0])
    return start[: len(maker)] == maker and (
        {word for word in start[len(maker) :] if not HARMLESS.fullmatch(word)} == name_words
    )


def unclear_heatsink(text):
    """Whether it mentions a heatsink without making clear that the drive has one, or has none."""
    rest = NO_HEATSINK.sub(" ", text)
    return bool(
        UNCLEAR_HEATSINK.search(text) or (HEATSINK.search(rest) and MAYBE_HEATSINK.search(rest))
    )


def has_heatsink(text):
    return bool(HEATSINK.search(NO_HEATSINK.sub(" ", text)))


def capacities(text):
    return {int(size) * (1000 if unit == "tb" else 1) for size, unit in CAPACITY.findall(text)}


def contradicts_type(text, storage_type):
    """WD sells an SSD and a hard drive as "Blue". A title that says neither contradicts neither."""
    says_ssd = bool(SSD.search(text))
    if storage_type == StorageType.SSD:
        return bool(HDD.search(text) or (MAYBE_HDD.search(text) and not says_ssd))
    return storage_type == StorageType.HDD and says_ssd


def contradicts_connection(text, connection):
    """A title that says nothing of it contradicts nothing, and neither does a blank spec."""
    says_m2 = bool(M2.search(text))
    if connection == StorageConnection.M2:
        return bool(TWO_AND_A_HALF.search(text) or (SATA.search(text) and not NVME.search(text)))
    if connection == StorageConnection.M2_SATA:
        return bool(TWO_AND_A_HALF.search(text) or NVME.search(text))
    if connection == StorageConnection.SATA:
        return bool(says_m2 or NVME.search(text))
    return False


def title_part_numbers(text):
    """Every word that looks like one. Looser than for memory: "LNS100-256RBNA" is one."""
    return [
        word
        for word in re.findall(r"[\w./-]+", without_connection(text))
        if len(word) >= 9
        and len(LETTER_BESIDE_DIGIT.findall(word)) >= 2
        and not CAPACITY.search(word)
        and "/s" not in word
    ]


def may_be_part_number(number, part_number):
    """Whether it may be this part number, which Retailers shorten or lengthen.

    Such as "MZ-VAP1T0" for "MZ-VAP1T0BW", and "WDS100T4G0E-00CPS0" for "WDS100T4G0E".
    """
    number, part_number = simplified(number), simplified(part_number)
    shorter, longer = sorted((number, part_number), key=len)
    return longer.startswith(shorter) and len(shorter) >= min(PART_NUMBER_START, len(part_number))


def model_words(text):
    """The words that are not a capacity, a heatsink, a part number or how it connects."""
    text = without_connection(text)
    for number in title_part_numbers(text):
        text = text.replace(number, " ")
    for spec in (NO_HEATSINK, HEATSINK, CAPACITY):
        text = spec.sub(" ", text)
    return words(text)


def without_connection(text):
    return CONNECTION.sub(" ", text)


def normalised(text):
    text = text.lower().replace("_", " ")
    for spelling, replacement in SPELLINGS:
        text = spelling.sub(replacement, text)
    return re.sub(r"\bwd(?:\s+wd)+\b", "wd", text)
