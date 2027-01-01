"""Whether a title names one power supply.

A Product's name is the model, then the wattage, efficiency rating, modularity, ATX version and
colour, as in "Elite Gold 850W Gold Fully Modular ATX3.1 White". The title has to start with the
model, and whatever else it states of these must agree.
"""

import re

from .suggestions import mentions_part_number, words

# The words that may follow the model. Any other may belong to the name of another model.
AFTER_MODEL = re.compile(
    r"atx\d*|pcie\d*|pci|gen|\d|full|fully|semi|non|modular|power|supply|psu|edition|certified"
    r"|quiet|workstation"
)
# Anywhere in a title, these mean another model or more than a new power supply, unless the name
# has them.
DOUBTFUL = re.compile(
    r"ii|iii|v[2-9]|pro|plus|max|shift|sfx|ice|arctic|core|rmx|bundle|combo|kit|used|renewed"
    r"|refurbished|le|limited|pg\d\w*"
)
RATINGS = {"bronze", "silver", "gold", "platinum", "titanium"}
COLOURS = {"white", "black"}
OTHER_WHITE = re.compile(r"\b(?:wht|snow)\b", re.IGNORECASE)
MODULARITY = re.compile(r"\b(full|fully|semi|non)[\s-]*modular", re.IGNORECASE)
ATX_VERSION = re.compile(
    r"\batx\s*(?:12\s*v\s*)?(?:ver(?:sion|\.)?\s*|v)?([23])\.(\d+)", re.IGNORECASE
)
OTHER_STANDARD = re.compile(r"\beps\s*(?:12\s*v\s*)?v?2\.\d+", re.IGNORECASE)
EIGHTY_PLUS = re.compile(r"\b80\s*(?:\+|plus\b)", re.IGNORECASE)
WATTS = re.compile(r"(\d{3,4})\s*(?:w\b|watts?\b)", re.IGNORECASE)
SEVERAL_THINGS = re.compile(r"\s\+\s")
# darkFlash sells Aigo's, and some titles start with both names, as in "DarkFlash Aigo AT650".
SECOND_BRANDS = {"aigo": {"darkflash"}}
# In the name, the model ends before the wattage.
AFTER_NAMED_MODEL = re.compile(r"\s\d{3,4}W\b.*")
# Codes that say exactly which unit it is, where a manufacturer prints them in titles.
PRINTED_CODE = re.compile(
    r"\b(?:cp-\d{7}(?:-\w+)?|mp[a-z]-\w{4}-\w{4,}(?:-\w+)?|gp-\w+(?:[\s-]+pg\d\w*)?)", re.IGNORECASE
)
# What may follow a part number without making it another one, as in "CP-9020199-UK".
REGION = r"(?:-?(?:uk|eu|us|na|au|cn|jp|kr|tw|in|ar|br|ww))?"


def names_same_supply(title, product):
    """Whether the title names this model, and contradicts nothing about it."""
    watts = capacity(product)
    # A code right after the model is not another model.
    plain = PRINTED_CODE.sub(" ", title)
    found = stated_words(plain)
    model = model_words(product)
    start = without_specs(plain, product)
    after = start[len(model) :]
    if not model or start[: len(model)] != model or (after and not AFTER_MODEL.fullmatch(after[0])):
        return False

    name = stated_words(product.name)
    given_watts = [int(number) for number in WATTS.findall(title)]
    # A smaller number can be what one of its connectors gives.
    if watts and given_watts and max(given_watts) != watts:
        return False
    if watts and not given_watts and not any(str(watts) in word for word in found):
        return False
    return not (
        SEVERAL_THINGS.search(title)
        # One that the name does not record cannot be checked, so it leaves doubt.
        or RATINGS & set(found) - set(name)
        or modularity(title) - modularity(product.name)
        or contradicts_atx_version(title, product)
        or ("white" in found) != ("white" in name)
        or any(DOUBTFUL.fullmatch(word) for word in set(found) - set(name))
        or contradicts_code(title, product)
    )


def could_be_another(title, product, others):
    """Whether another power supply's model is this one's and more, such as "GSK850 V2".

    A title that leaves out the rest then fits this one too, so only its code can settle it.
    """
    if has_code(title, product):
        return False
    model = set(model_words(product))
    return any(
        other.manufacturer.lower() == product.manufacturer.lower()
        and capacity(other) == capacity(product)
        and set(model_words(other)) > model
        and ("white" in stated_words(other.name)) == ("white" in stated_words(product.name))
        for other in others
    )


def has_code(title, product):
    """Whether the title has the part number, and that is more than words of the name."""
    is_code = not set(words(product.part_number)) <= set(words(product.name))
    return is_code and mentions_part_number(title, product)


def contradicts_code(title, product):
    """Whether the title has another code. A longer one, such as "MPE-A501-AFCAG-3", is another."""
    part_number = plain_code(product.part_number)
    return any(
        code[:2] == part_number[:2]
        and not part_number.startswith(code)
        and not re.fullmatch(re.escape(part_number) + REGION, code)
        for code in map(plain_code, PRINTED_CODE.findall(title))
    )


def plain_code(code):
    return re.sub(r"[\s-]+", "-", code.strip().lower())


def contradicts_atx_version(title, product):
    """Whether the title states an ATX version that the name does not.

    Manufacturers sell a newer version under the same name, so one that the name does not record
    leaves doubt, unless the title has the part number.
    """
    recorded = atx_versions(product.name)
    return bool(atx_versions(title) - recorded) and (bool(recorded) or not has_code(title, product))


def atx_versions(text):
    return set(ATX_VERSION.findall(text))


def capacity(product):
    """`product` is read as a plain Product, which leaves the wattage in its other table."""
    return product.powersupply.capacity_watts


def stated_words(text):
    """The words, with "ATX 12V Ver. 3.1" as "atx31" and without "80 PLUS"."""
    text = OTHER_WHITE.sub("white", OTHER_STANDARD.sub(" ", text))
    text = ATX_VERSION.sub(r" atx\1\2 ", text)
    return words(EIGHTY_PLUS.sub(" ", text))


def modularity(text):
    return {
        "full" if kind.lower() == "fully" else kind.lower() for kind in MODULARITY.findall(text)
    }


def model_words(product):
    return without_specs(AFTER_NAMED_MODEL.sub("", product.name), product)


def without_specs(text, product):
    """The words without the manufacturer at the start, the wattage, rating and colour."""
    watts = str(capacity(product))
    maker = set(words(product.manufacturer))
    maker |= SECOND_BRANDS.get(product.manufacturer.lower(), set())
    kept = []
    for word in stated_words(text):
        word = re.sub(rf"{watts}w$", watts, word)  # "PMT850W"
        is_maker = not kept and word in maker
        is_watts = word in {watts, "w", "watt", "watts"} or WATTS.fullmatch(word)
        if not (is_maker or is_watts or word in RATINGS | COLOURS):
            kept.append(word)
    return kept
