"""Tells from a Listing's title whether it is a particular memory kit. Any doubt means it is not.

Kits differ in numbers that every title is full of, so each is read by what it is, and compared
with the same one in the Product's name, such as "Vengeance RGB 32GB (2x16GB) DDR5-6000 CL36 Black".
"""

import re
from typing import NamedTuple

from .suggestions import words

WITHOUT_RGB = re.compile(r"\bnon[- ]?rgb\b")
SPELLINGS = [
    (re.compile("[\u2010\u2011]"), "-"),  # Other hyphens.
    (re.compile("×"), "x"),
    (WITHOUT_RGB, " "),
    (re.compile(r"\bteam ?group\b|\bteam\b(?=\s+t-?force)"), "team group"),
    (re.compile(r"\bgray\b"), "grey"),
]
MEMORY_TYPE = re.compile(r"\bddr\d")
MODULES = re.compile(r"\b(\d)\s*x\s*(\d+)\s*gb\b|\b(\d+)\s*gb\s*x\s*(\d)\b")
CAPACITY = re.compile(r"\b(\d+)\s*gb\b")
SPEED = re.compile(r"(?:\bddr\d[\s-]+|\b)(\d{4,5})\s*(?:mhz|mt/?s)\b|\bddr\d[\s-]+(\d{4,5})\b")
# "CL36", "C16", or all of the timings, which start with it.
LATENCY = re.compile(r"\b(?:cl?\s*)?(\d{2})(?:-\d{2,3}){2,}\b|\bcl?\s*(\d{2})\b")
COLOUR = re.compile(r"\b(?:black|white|grey|silver|gold|red|blue|green|pink|maroon)\b")
# Where a title stops naming the kit and starts to describe it.
SEPARATOR = re.compile(r"\s[-/]\s|[–—|,;:]")
# What can stand beside the name without changing which kit it is.
HARMLESS = re.compile(
    r"memory|d?ram|kits?|u|dimm|udimm|pin|desktop|gaming|dual|single|channel|module|intel|xmp|amd|expo"
    r"|ready|series|low|profile|\d+v?"
)
# Anywhere in the title, these mean another version if the name lacks them.
VERSION = re.compile(
    r"a?rgb|lpx|rs|pro|neo|royal|blade|elite|ultra|platinum|titanium|renegade|cudimm"
    r"|cherry|blossom|warzone|ari|hatsune|limited|dummy|enhancement"
)
NOT_ONE_KIT = re.compile(
    r"\b(?:so-?dimm|laptop|notebook|server|registered|r-?dimm|used|second hand|renewed|refurbished"
    r"|open box|bundle|combo)\b|\s\+\s"
)
SPEC_WORD = re.compile(r"ddr|cl?\d|pc\d", re.IGNORECASE)
LETTER_BESIDE_DIGIT = re.compile(r"(?=[a-z]\d|\d[a-z])", re.IGNORECASE)


class Kit(NamedTuple):
    """Everything the text says of each kind, so two different values are both there."""

    memory_type: set
    modules: set  # Pairs of their number and the size of each.
    capacity: set
    speed: set
    latency: set
    colour: set


def names_same_kit(title, product, has_part_number=False):
    """Whether the title says everything that the Product's name does, and nothing else.

    With the Product's part number, from the Retailer or in the title, it may leave out specs. Only
    one in the title excuses leaving out a word such as "RGB", because Retailers sometimes give a
    part number of another version.
    """
    if NOT_ONE_KIT.search(usual(title)):
        return False
    numbers = {simplified(number) for number in part_numbers(title)}
    if numbers - {simplified(product.part_number)}:
        return False
    found, name = read_kit(title), read_kit(product.name)
    title_words, name_words = set(model_words(title)), set(model_words(product.name))
    if any(VERSION.fullmatch(word) for word in title_words - name_words):
        return False
    if "rgb" in name_words and WITHOUT_RGB.search(title.lower()):
        return False
    if not numbers and not name_words <= title_words:
        return False
    if has_part_number or numbers:
        # A short name says less than the title, but a colour it lacks is still another version.
        return found.colour <= name.colour and all(
            not expected or given <= expected
            for given, expected in zip(found[:-1], name[:-1], strict=True)
        )

    maker = words(usual(product.manufacturer))
    start = model_words(SEPARATOR.split(usual(title), maxsplit=1)[0])
    return bool(
        name_words  # Numbers alone could be those of another series.
        and all(found[:-1])
        and found == name
        and start[: len(maker)] == maker
        and name_words - {"amd", "expo"} <= set(start)
        and all(HARMLESS.fullmatch(word) for word in set(start) - {*maker, *name_words})
    )


def may_be_expo_version(title, product, others):
    """Whether the title mentions EXPO, and another version of the kit is named after it.

    Most kits support it without saying so in their names, so it is no doubt by itself.
    """
    if "expo" not in words(title) or "expo" in words(product.name):
        return False
    kit = read_kit(product.name)[:-1]
    name = {*model_words(product.name), "amd", "expo"}
    return any(
        read_kit(other.name)[:-1] == kit and set(model_words(other.name)) == name
        for other in others
        if other.manufacturer == product.manufacturer
    )


def read_kit(text):
    text = usual(text)
    modules = set()
    for count, size, size_first, count_last in MODULES.findall(text):
        modules.add((int(count or count_last), int(size or size_first)))
    capacity = {int(size) for size in CAPACITY.findall(MODULES.sub(" ", text))}
    return Kit(
        memory_type=set(MEMORY_TYPE.findall(text)),
        modules=modules,
        capacity=capacity | {count * size for count, size in modules},
        speed={"".join(speed) for speed in SPEED.findall(text)},
        latency={"".join(latency) for latency in LATENCY.findall(text)},
        colour=set(COLOUR.findall(text)),
    )


def model_words(text):
    """The words that are not one of the specs, such as "vengeance" and "rgb"."""
    text = usual(text)
    for number in part_numbers(text):
        text = text.replace(number, " ")
    for spec in (MODULES, CAPACITY, SPEED, LATENCY, MEMORY_TYPE, COLOUR):
        text = spec.sub(" ", text)
    return words(text)


def part_numbers(text):
    """Every word that looks like one, such as "KF432C16BB2AK2/64", whoever's it is."""
    return [
        word
        for word in re.findall(r"[\w./-]+", text)
        if len(word) >= 9
        and not SPEC_WORD.match(word)
        and len(LETTER_BESIDE_DIGIT.findall(word)) >= 3
    ]


def simplified(part_number):
    return re.sub(r"[\W_]", "", part_number).lower()


def usual(text):
    text = text.lower()
    for spelling, replacement in SPELLINGS:
        text = spelling.sub(replacement, text)
    return text
