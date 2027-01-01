"""Whether a title names one case, and not another version of it.

Cases differ by one word, such as the colour, "Mesh" or "RGB", and titles go on to describe them
at length. So the start of the title must name exactly the case, colour included, and the rest must
not suggest another or more than a case.
"""

import re

from .suggestions import mentions_part_number, words

# The words that name the case end at the first of these.
SEPARATOR = re.compile(r"\s[-+]\s|[–—|,;:(]")
# What a title can have beside the name. "Compact" and "Mini" are also the names of models, such as
# "O11 Vision Compact", so they only count before what they describe.
FILLER = re.compile(
    r"\b(?:(?:compact|large) (?=(?:dual|mid|mini|micro|m?atx)\b)|dual chamber|e ?atx|m ?atx"
    r"|micro ?atx|atx|mini ?itx|m ?itx|itx|(?:mid|full|mini|small) ?tower|modular chassis|chassis"
    r"|case|(?:(?:gaming|pc|computer|smart) )+(?=(?:case|chassis)\b)|(?<=\btg )panel)\b"
)
# An accessory is named after the case as well, but then nothing says that it is one.
IS_A_CASE = re.compile(r"\b(?:case|chassis|cabinet|tower)\b")
COLOUR_PATTERN = (
    "black|white|silver|gr[ae]y|pink|red|blue|green|orange|purple|yellow|gold|beige|brown|cherry"
    "|milk|panda|mint"
)
COLOUR = re.compile(COLOUR_PATTERN)
# A colour can also come right after the name, as in "Case – White, 3x Fans" and "Case (Black)",
# or at the end, as in "Case – USB-C - White".
COLOUR_AFTER_NAME = re.compile(
    rf"\W*((?:{COLOUR_PATTERN})\b(?:\s+(?:{COLOUR_PATTERN})\b)*)\s*(?:$|[–—,;)]|-\s)"
)
COLOUR_AT_END = re.compile(rf"\s[-–—]\s*({COLOUR_PATTERN})\s*$")
# The sizes of motherboard that a title can name, and which of them a case holds at most.
BOARD_SIZES = {
    "Mini-ITX": re.compile(r"\b(?:mini[ -]?|m-?)?itx\b"),
    "Micro-ATX": re.compile(r"\b(?:micro[ -]?|m-?)atx\b"),
    "ATX": re.compile(r"(?<!micro[ -])(?<!m-)\batx\b|\beatx\b"),
}
TEMPERED_GLASS = re.compile(r"\btempered glass\b")
# HYTE writes "X50 Air" as "X50A" too, and the glass one as "X50G" or "X50".
X50 = re.compile(r"\bx50([ag])\b")
# Anywhere in the title, these mean something else is for sale. But a "+" can also join fans,
# materials, ports, and the radiators that fit.
NOT_ONLY_A_CASE = re.compile(
    r"\s\+\s(?!\d+ ?x? ?(?:\d+ ?mm )?(?:a?rgb |pwm )*fans?\b|(?:\d+ ?mm )?(?:tempered )?glass\b"
    r"|steel\b|alumini?um\b|wood\b|usb[ -](?:\d|type|c\b)|\d ?x \d+ ?mm\s*(?:[,;]|$))"
    r"|\b(?:bundle|combo|kit|used|renewed|refurbished|second hand|open box|only"
    r"|replacement|spare"
    r"|\d{3,4} ?w(?:atts?)?)\b"
)
# The same, if the title says that the case comes with it. Fans are fine.
SOLD_WITH_MORE = re.compile(
    r"\b(?:includ(?:es|ing)|comes with|with)\b[^,;|–—)]*"
    r"\b(?:psu|power supply|aio|cooler|[gr]tx|rx \d{3,4}|radeon|ssd|cpu)\b"
)
# One that is sold with a power supply is not the case alone. But titles also say which fit.
POWER_SUPPLY = re.compile(r"\b(?:psu|power supply)\b")
ABOUT_ITS_PLACE = re.compile(
    r"\b(?:atx|sfx|sfx-l|mounted) (?:psu|power supply)\b"
    r"|\b(?:psu|power supply) (?:chamber|shroud|cover|length|clearance|support)\b"
)
# What the rest says about the front of the case, when that is what tells two versions apart.
GLASS_FRONT = re.compile(r"\b(?:glass front|front (?:tempered )?glass|acoustic glass)\b")
MESH_FRONT = re.compile(r"\b(?:mesh front|front mesh|micro-mesh)\b")
# Antec trims its white cases with birch and the others with walnut.
WHITE_TRIM = re.compile(r"\bbirch\b")
# The part numbers of the manufacturers that have them.
CODE = re.compile(
    r"\b(?:90dc\w+-\w+|c[cm]-h\d\w+-\w+|(?:mf|e|c)\d{3}\w?-\w{4}-\w+|cgr-\w+(?:-\w+)*"
    r"|cs-hyte-\w+-\w+|gb-ac\w+|0-761345-\d+-\d"
    r"|cc-\d{7}-ww|mc[bcf]-\w+-\w+-\w+|(?:h|mb|q)\d{3}\w?-\w{4}-\w+|td500v2-\w+-\w+|en\d{5})\b"
)


def names_same_case(title, product):
    """Whether the title names exactly this case, and contradicts nothing about it."""
    title = title.lower()
    start, rest = split_title(title)
    found = name_words(start)
    if not colours(found):
        if after := COLOUR_AFTER_NAME.match(rest):
            found += words(after[1])
            rest = rest[after.end(1) :]
        elif at_end := COLOUR_AT_END.search(rest):
            found += words(at_end[1])
            rest = rest[: at_end.start()]

    maker = words(product.manufacturer)
    name = name_words(product.name.lower())
    if found[: len(maker)] != maker or sorted(found[len(maker) :]) != sorted(name):
        return False
    return not (
        not IS_A_CASE.search(title)
        or NOT_ONLY_A_CASE.search(title)
        or SOLD_WITH_MORE.search(title)
        or POWER_SUPPLY.search(ABOUT_ITS_PLACE.sub(" ", title))
        or any(code != product.part_number.lower() for code in CODE.findall(title))
        or contradicts_size(start, product.largest_motherboard)
        or colours(words(rest)) - set(name)
        or (maker == ["antec"] and "white" not in name and WHITE_TRIM.search(rest))
        or ({"mesh", "air"} & set(name) and GLASS_FRONT.search(rest))
        or ({"glass", "tg"} & set(name) and MESH_FRONT.search(rest))
    )


def describes_another_case(title, product, others):
    """Whether the title goes on to say what sets a longer name apart, such as "RGB Fans".

    Then it may have left that out of the name. It may also give another Product's part number.
    """
    _, rest = split_title(title.lower())
    described = set(name_words(rest))
    if "mesh" in described:
        described.add("air")
    if GLASS_FRONT.search(rest):
        described.add("glass")
    name = set(name_words(product.name.lower()))
    for other in others:
        if other.manufacturer != product.manufacturer:
            continue
        other_name = set(name_words(other.name.lower()))
        if other_name > name and other_name - name <= described:
            return True
        is_code = not set(words(other.part_number)) <= set(words(other.name))
        if is_code and mentions_part_number(title, other):
            return True
    return False


def contradicts_size(start, largest):
    """Whether the largest motherboard that the name gives is not the largest that fits.

    "ATX" for an E-ATX case says nothing, because most titles call those ATX.
    """
    stated = [size for size, pattern in BOARD_SIZES.items() if pattern.search(start)]
    return bool(stated and largest) and stated[-1] != largest.replace("E-ATX", "ATX")


def split_title(title):
    """The part that names the case, and the part that describes it."""
    start = SEPARATOR.split(title, maxsplit=1)[0]
    return start, title[len(start) :]


def name_words(text):
    """Its words without those that any case can have, and spelled as in the Products' names."""
    text = X50.sub(lambda letter: "x50 air" if letter[1] == "a" else "x50", text)
    # A "+" at the end of a word is part of the name, as in "H9 Flow RGB+".
    text = re.sub(r"(?<=\w)\+", " plus", text.replace("-", " "))
    text = TEMPERED_GLASS.sub("tg", text)
    return words(FILLER.sub(" ", text))


def colours(found):
    return {word for word in found if COLOUR.fullmatch(word)}
