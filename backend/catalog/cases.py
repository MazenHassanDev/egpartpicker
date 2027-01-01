"""Whether a title names one case, and not another version of it.

Cases differ by one word, such as the colour, "Mesh" or "RGB", and titles go on to describe them
at length. So the start of the title must name exactly the case, colour included, and the rest must
not suggest another or more than a case.
"""

import re

from .suggestions import words

# The words that name the case end at the first of these.
SEPARATOR = re.compile(r"\s[-+]\s|[–—|,;:(]")
# What a title can have beside the name. "Compact" and "Mini" are also the names of models, such as
# "O11 Vision Compact", so they only count before what they describe.
FILLER = re.compile(
    r"\b(?:(?:compact|large) (?=(?:dual|mid|mini|micro|m?atx)\b)|dual chamber|e ?atx|m ?atx"
    r"|micro ?atx|atx|mini ?itx|m ?itx|itx|(?:mid|full|mini) ?tower|modular chassis|chassis|case"
    r"|(?:gaming|pc) (?=(?:case|chassis)\b)|panel)\b"
)
COLOURS = (
    "black|white|silver|gr[ae]y|pink|red|blue|green|orange|purple|yellow|gold|beige|brown|cherry"
    "|milk|panda|mint"
)
COLOUR = re.compile(COLOURS)
# A colour can also come right after the name, as in "Case – White, 3x Fans" and "Case (Black)".
COLOUR_AFTER_NAME = re.compile(rf"\W*((?:{COLOURS})\b(?:\s+(?:{COLOURS})\b)*)\s*(?:$|[–—,;)])")
TEMPERED_GLASS = re.compile(r"\btempered glass\b")
# HYTE writes "X50 Air" as "X50A" too, and the glass one as "X50G" or "X50".
X50 = re.compile(r"\bx50([ag])\b")
# Anywhere in the title, these mean something else is for sale. But a "+" can also join fans,
# materials, ports, and the radiators that fit.
NOT_ONLY_A_CASE = re.compile(
    r"\s\+\s(?!\d+ ?x? ?(?:\d+ ?mm )?(?:a?rgb |pwm )*fans?\b|(?:\d+ ?mm )?(?:tempered )?glass\b"
    r"|steel\b|alumini?um\b|wood\b|usb[ -](?:\d|type|c\b)|\d ?x \d+ ?mm\s*(?:[,;]|$))"
    r"|\b(?:bundle|combo|kit|used|renewed|refurbished|second hand|open box|only"
    r"|\d{3,4} ?w(?:atts?)?)\b"
)
# One that is sold with a power supply is not the case alone. But titles also say which fit.
POWER_SUPPLY = re.compile(r"\b(?:psu|power supply)\b")
ABOUT_ITS_PLACE = re.compile(
    r"\b(?:atx|sfx|sfx-l|mounted) (?:psu|power supply)\b"
    r"|\b(?:psu|power supply) (?:chamber|shroud|cover|length|clearance|support)\b"
)
# What the rest says about the front of the case, when that is what tells two versions apart.
GLASS_FRONT = re.compile(r"\b(?:glass front|front glass|acoustic glass)\b")
MESH_FRONT = re.compile(r"\b(?:mesh front|front mesh|micro-mesh)\b")


def names_same_case(title, product):
    """Whether the title names exactly this case, and contradicts nothing about it."""
    title = title.lower()
    start = SEPARATOR.split(title, maxsplit=1)[0]
    rest = title[len(start) :]
    found = name_words(start)
    if (after := COLOUR_AFTER_NAME.match(rest)) and not colours(found):
        found += words(after[1])
        rest = rest[after.end(1) :]

    maker = words(product.manufacturer)
    name = name_words(product.name.lower())
    if found[: len(maker)] != maker or sorted(found[len(maker) :]) != sorted(name):
        return False
    return not (
        NOT_ONLY_A_CASE.search(title)
        or POWER_SUPPLY.search(ABOUT_ITS_PLACE.sub(" ", title))
        or colours(words(rest)) - set(name)
        or ({"mesh", "air"} & set(name) and GLASS_FRONT.search(rest))
        or ({"glass", "tg"} & set(name) and MESH_FRONT.search(rest))
    )


def name_words(text):
    text = X50.sub(lambda letter: "x50 air" if letter[1] == "a" else "x50", text)
    # A "+" at the end of a word is part of the name, as in "H9 Flow RGB+".
    text = re.sub(r"(?<=\w)\+", " plus", text.replace("-", " "))
    text = TEMPERED_GLASS.sub("tg", text)
    return words(FILLER.sub(" ", text))


def colours(found):
    return {word for word in found if COLOUR.fullmatch(word)}
