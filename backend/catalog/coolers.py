"""Whether a title names one cooler.

A Product's name is the model with its radiator size, lighting, display and colour, as in
"MasterLiquid ATMOS II LCD 360 Black". Coolers differ by one such word, so the start of the title
has to have all of them, and no other word that is not known to only describe a cooler.
"""

import re

from .models import CoolerType
from .suggestions import words

# Where the start of the title, which names the cooler, ends.
END_OF_START = re.compile(
    r"\s[-/|]\s|[–—|,;:(]|\b(?:with|for|compatible|supports?)\b", re.IGNORECASE
)
# What may be there beside the model. Any other word may belong to the name of another one.
DESCRIPTION = re.compile(
    r"cpu|processor|air|liquid|water|hydro|aio|closed?|loop|cooler|cooling|system|fans?|radiator"
    r"|single|dual|twin|triple|tower|slim|low|profile|premium|pwm|heat"
    r"|pipes?|heatpipes?|\d|92mm|120mm|140mm"
)
# Anywhere in a title, these mean another version, or not a new cooler, unless the name has them.
DOUBTFUL = re.compile(
    r"\b(?:(?<!box )v[2-9](?! (?:pumps?|bearings?)\b)|used|renewed|refurbished|open box|bundle"
    r"|combo|replacement|spare)\b"
)
SEVERAL_THINGS = re.compile(r"\s\+\s(?!\d+\s?mm)")  # Not "120mm + 140mm Fans".
# One title for two colours, as in "A13 360 / WHITE".
SEVERAL_COLOURS = re.compile(r"/\s*(?:white|black)\b|\b(?:white|black)\s*/", re.IGNORECASE)
COLOURS = {"white", "black"}
OTHER_COLOURS = {"grey", "gray", "silver", "pink", "red", "blue", "green"}
LIGHTING = {"argb", "rgb"}
# What one version can have and another lacks.
FEATURES = LIGHTING | {"lcd", "digital"}
RADIATOR = re.compile(r"\b(240|280|360|420)[\s-]?(?:mm|radiator)\b", re.IGNORECASE)
# The part numbers that manufacturers print in titles: Cooler Master, ASUS, Arctic, Lian Li, NZXT,
# Xigmatek, Corsair and MSI.
PRINTED_CODE = re.compile(
    r"\b(?:(?:ml[wxy]|ma[mpyz]|rr)-\w{4}-\w{4,}-\w{2}|90rc\w{4}(?:-\w+)?|acfre\w+|ga2\w+"
    r"|rl-kr\w+-\w+|en4\d{4}|cw-\d{7}(?:-\w+)?|306-\w{7}-\w+)\b",
    re.IGNORECASE,
)
# In ASUS's, what comes after these says only where it is sold.
ASUS_MODEL = re.compile(r"90rc\w{4}", re.IGNORECASE)
SPELLINGS = [
    # Without "high", it can be part of a name, as in "Galahad II Trinity Performance".
    (re.compile(r"\bhigh[\s-]performance\b", re.IGNORECASE), " "),
    (re.compile(r"\ba-rgb\b", re.IGNORECASE), "argb"),
    (re.compile(r"\ball[\s-]in[\s-]one\b", re.IGNORECASE), "aio"),
    (re.compile(r"\bcoolermaster\b", re.IGNORECASE), "cooler master"),
    (re.compile(r"\bmaster\s(?=(?:liquid|air)\b)", re.IGNORECASE), "master"),
    (re.compile(r"\b(?:wht|wh|snow)\b", re.IGNORECASE), "white"),
    (re.compile(r"\b([a-z]{1,3}\d?)-(?=\d{3})", re.IGNORECASE), r"\1"),  # CC-2313
    (re.compile(r"(?<=\d{3})(?=se\b)", re.IGNORECASE), " "),  # 360SE
]


def names_same_cooler(title, product):
    """Whether the title starts with exactly this model, and contradicts nothing about it."""
    # A code right after the model is not another model.
    plain = PRINTED_CODE.sub(" ", title)
    start = stated_words(END_OF_START.split(plain.strip(), maxsplit=1)[0])
    maker = stated_words(product.manufacturer)
    if start[: len(maker)] == maker:
        start = start[len(maker) :]
    elif start[:1] != ["aorus"]:  # Gigabyte's titles can leave out the manufacturer.
        return False
    name = set(stated_words(product.name))
    found = set(stated_words(plain))
    if not start or start[0] not in name or not name - COLOURS <= set(start):
        return False
    return not (
        any(not describes(word, product) for word in set(start) - name - COLOURS)
        or contradicts_colour(found, name)
        or OTHER_COLOURS & found - name
        or contradicts_type(found - name, product)
        or contradicts_radiator(title, product)
        or contradicts_code(title, product)
        or set(DOUBTFUL.findall(" ".join(stated_words(plain)))) - name
        or SEVERAL_THINGS.search(title)
        or SEVERAL_COLOURS.search(title)
    )


def could_be_another(title, product, others):
    """Whether the title also has every word of a longer name, such as "120 SE ARGB".

    Where only the description has the rest, as in "120 SE — ARGB Fans", it can mean either. So can
    "120 SE ARGB Black", if the one in black has no lighting.
    """
    name = set(stated_words(product.name))
    found = set(stated_words(title))
    names = [
        set(stated_words(other.name))
        for other in others
        if other.manufacturer.lower() == product.manufacturer.lower()
    ]
    # "360 — LCD Screen" can mean the "360 LCD", even if its colour is not stated.
    plain = name - COLOURS
    if any(plain < other and (other - name) & found & FEATURES for other in names):
        return True
    return any(name < other <= found for other in names) or (
        "black" in found - name
        and any(other - LIGHTING == name - LIGHTING | {"black"} for other in names)
    )


def describes(word, product):
    """Whether the word only describes the cooler. Its radiator's size does too."""
    return DESCRIPTION.fullmatch(word) or word in {f"{size}mm" for size in radiator_sizes(product)}


def contradicts_colour(found, name):
    """A name without a colour is that of the only one, or of the one that is not white."""
    colours = found & COLOURS
    if name & COLOURS:
        return colours != name & COLOURS
    return "white" in colours


def contradicts_type(others, product):
    """`others` are the words of the title that the name does not have."""
    kind = product.cooler.cooler_type
    return (kind == CoolerType.AIR and bool(others & {"liquid", "aio", "water", "hydro"})) or (
        kind == CoolerType.LIQUID and bool(others & {"air", "tower"})
    )


def contradicts_radiator(title, product):
    return bool(set(RADIATOR.findall(title)) - radiator_sizes(product))


def radiator_sizes(product):
    """A name can have the size when the spec is blank."""
    return {str(product.cooler.radiator_mm), *words(product.name)}


def contradicts_code(title, product):
    """Whether the title has a part number that is not known to be this Product's."""
    return any(
        plain_code(code) != plain_code(product.part_number) for code in PRINTED_CODE.findall(title)
    )


def plain_code(code):
    asus = ASUS_MODEL.match(code)
    return (asus[0] if asus else code.strip()).lower()


def stated_words(text):
    for pattern, spelling in SPELLINGS:
        text = pattern.sub(spelling, text)
    return [word for word in words(text) if word != "edition"]
