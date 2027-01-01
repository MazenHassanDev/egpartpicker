"""Whether a title names one graphics card, and not another version of it.

Cards differ by a suffix, the memory, "OC" or the colour, and titles go on to describe them at
length. So the start of the title must name exactly the card, and the rest must not suggest another.
The address of its page can do that too.
"""

import re

from .suggestions import words

# The words that name the model end at the first of these.
SEPARATOR = re.compile(r"\s-\s|[–—|,;:(]")
# What a title can have beside the model. The Chipset's maker and the kind of memory add nothing,
# and what has numbers in it is about the slot or the memory bus.
FILLER = re.compile(
    r"\b(?:geforce|radeon|nvidia|amd|intel|graphics?|cards?|gpu|edition|g?ddr\d\w?"
    r"|pci(?: ?e| express)(?: \d\.\d)?(?: x\d+)?|\d+ ?bit(?: memory)?)\b"
)
MEMORY = re.compile(r"\b(\d{1,2}) ?gb?\b")
# Anywhere in the title, these mean something else is for sale. But a "+" can join the card's ports,
# as in "3x DP 2.1 + 1x HDMI 2.1", and "x8 used" is about the slot.
NOT_ONLY_A_CARD = re.compile(
    r"\s\+\s(?!(?:\d ?[x×] ?)?(?:hdmi|dp|displayport)\b(?![^,+]*\bcable))"
    r"|\b(?:only|bundle|combo|(?<!x8 )used|renewed|refurbished|second hand|open box|laptop|computer"
    r"|(?:gaming|desktop) pc)\b"
)
# After the model, these still mean another version. "SFF" does not, because NVIDIA calls many
# cards "SFF-Ready".
OTHER_VERSION = re.compile(
    r"ti|super|xtx?|gre|plus|v\d|rev|lhr|pink|evo|btf|lp|low|master|elite|launch|dhahab"
    r"|noctua|hatsune|miku|waterforce|waterblock"
)
# The same, but only as a phrase, because cards are often described as black.
BLACK_EDITION = re.compile(r"\bblack (?:oc )?edition\b")
# How each manufacturer but MSI writes its model numbers, or the start of one.
MODEL_NUMBER = re.compile(
    r"\b(?:gv-[nr]\d\w+|(?:rtx|rx)\d{4}\w*-o?\d+g|vcg\d\w+|zt-\w+|ne\d\w+-\w+|rx-\d\d\w+"
    r"|\d{5}-\d\d-\d\dg)\b"
)
# Words of some names that also describe any card: "3 x DisplayPort" and "RGB Lighting".
DESCRIPTIVE = {"x", "rgb"}


def read_card(text):
    """The words that name a card, its memory sizes, and whether it says OC and white."""
    text = text.lower().replace("™", " ").replace("®", " ").replace("-", " ")
    text = re.sub(r"\boverclocked\b", "oc", text)
    # Before `words`, which reads "2X 8GB" as two memory modules.
    memory = {int(size) for size in MEMORY.findall(text)}
    found = set(words(MEMORY.sub(" ", text)))
    # "ICE" is Gigabyte's white, and stays as part of the name.
    return found - {"oc", "white"}, memory, "oc" in found, bool(found & {"white", "ice"})


def is_code(part_number):
    """MSI's part numbers are whole names, which titles and longer names contain."""
    return "-" in part_number or " " not in part_number


def names_same_card(title, product):
    """Whether the title starts with exactly this card, and what follows does not contradict it."""
    # Its own model number says nothing that the rest of the title can contradict.
    own = product.part_number.strip().lower()
    lowered = title.lower()
    if is_code(own):
        lowered = re.sub(code_pattern(own), " ", lowered)
    start = SEPARATOR.split(lowered, maxsplit=1)[0]
    after_start = lowered[len(start) :]
    maker = words(product.manufacturer.replace("-", " "))
    if NOT_ONLY_A_CARD.search(lowered) or words(start)[: len(maker)] != maker:
        return False
    if MODEL_NUMBER.search(lowered):
        return False  # Its own is already removed, so this is another card's.
    # "ZOTAC GAMING" is the brand, unlike the "GAMING" of other cards' names.
    start = re.sub(r"\bzotac gaming\b", "zotac", start)

    def read_name(text):
        return read_card(FILLER.sub(" ", re.sub("[™\u2010\u2011-]", " ", text)))

    name_words, name_memory, name_oc, name_white = read_name(product.name.lower())
    title_words, _, title_oc, _ = read_name(start)
    _, memory, any_oc, white = read_card(lowered)
    rest = read_card(after_start)[0]
    return (
        title_words - set(maker) == name_words
        and memory == name_memory
        and title_oc == name_oc
        # A title whose model leaves "OC" out may still say it later.
        and (name_oc or not any_oc)
        and white == name_white
        and bool(BLACK_EDITION.search(lowered)) == ("black" in name_words)
        # "LC" is how ASUS names its liquid-cooled cards.
        and ("liquid" not in rest or bool(name_words & {"liquid", "lc"}))
        and ("lc" not in rest or "lc" in name_words)
        and not any(OTHER_VERSION.fullmatch(word) for word in rest - name_words)
    )


def mentions_another_card(title, product, others):
    """Whether the title gives the model number of another card."""
    numbers = (other.part_number.strip().lower() for other in others)
    return any(is_code(number) and has_code(title.lower(), number) for number in numbers)


def address_names_another_version(url, title):
    """Whether the Listing's address names a version that its title leaves out.

    El Badr's title for a "ProArt RTX 5090" has no "OC", but its address has ASUS's code for it,
    "o32g". An address that only leaves something out is no doubt, because many are short.
    """
    page = re.sub(r"\bo(\d+g)\b", r"oc \1", url.rstrip("/").rsplit("/", 1)[-1].lower())
    page_words, _, page_oc, page_white = read_card(page)
    title_words, _, title_oc, title_white = read_card(title)
    return (
        (page_oc and not title_oc)
        or (page_white and not title_white)
        or any(OTHER_VERSION.fullmatch(word) for word in page_words - title_words)
    )


def describes_another_version(title, product, others):
    """Whether the rest of the title has a word that only a longer name of another card has.

    PNY sells a "Triple Fan" and an "ARGB EPIC-X RGB Triple Fan", so "Triple Fan – ARGB" is a doubt.
    For a card without such a version, "ARGB" only describes it.
    """
    title = title.lower()
    start = SEPARATOR.split(title, maxsplit=1)[0]
    # "Core Clock" is not Zotac's "SOLID CORE".
    rest = read_card(re.sub(r"\bcore clock\b", " ", title[len(start) :]))[0]
    name = read_card(product.name)[0]
    names = [read_card(other.name)[0] for other in others if is_same_maker(other, product)]
    return any(name < longer and rest & (longer - name - DESCRIPTIVE) for longer in names)


def is_same_maker(one, other):
    return one.manufacturer.lower() == other.manufacturer.lower()


def has_code(text, number):
    """A hyphen continues a model number, so "X" is not in "X-O"."""
    return bool(re.search(code_pattern(number), text))


def code_pattern(number):
    return rf"(?<![\w-]){re.escape(number)}(?![\w-])"
