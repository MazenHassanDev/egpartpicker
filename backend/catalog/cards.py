"""Whether a title names one graphics card, and not another version of it.

Cards differ by a suffix, the memory, "OC" or the colour, and titles go on to describe them at
length. So the start of the title must name exactly the card, and the rest must not suggest another.
"""

import re

from .suggestions import words

# The words that name the model end at the first of these.
SEPARATOR = re.compile(r"\s-\s|[–—|,;:(]")
# What a title can have beside the model. The Chipset's maker and the kind of memory add nothing,
# and what has numbers in it is about the slot or the memory bus.
FILLER = re.compile(
    r"\b(?:geforce|radeon|nvidia|amd|intel|graphics?|cards?|gpu|edition|g?ddr\d\w?"
    r"|pci(?: ?e| express)(?: \d\.\d)?(?: x\d+)?|\d+ ?bit)\b"
)
MEMORY = re.compile(r"\b(\d{1,2}) ?gb?\b")
# Anywhere in the title, these mean something else is for sale.
NOT_ONLY_A_CARD = re.compile(
    r"\s\+\s|\b(?:bundle|combo|used|renewed|refurbished|second hand|open box|laptop|computer"
    r"|(?:gaming|desktop) pc)\b"
)
# After the model, these still mean another version. "SFF" does not, because NVIDIA calls many
# cards "SFF-Ready".
OTHER_VERSION = re.compile(
    r"ti|super|xtx?|gre|plus|v\d|rev|lhr|pink|evo|btf|lp|low|master|elite|launch|dhahab"
)
# The same, but only as a phrase, because cards are often described as black.
BLACK_EDITION = re.compile(r"\bblack (?:oc )?edition\b")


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
    # "ZOTAC GAMING" is the brand, unlike the "GAMING" of other cards' names.
    start = re.sub(r"\bzotac gaming\b", "zotac", start)

    def read_name(text):
        return read_card(FILLER.sub(" ", text.replace("™", " ")))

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


def has_code(text, number):
    """A hyphen continues a model number, so "X" is not in "X-O"."""
    return bool(re.search(code_pattern(number), text))


def code_pattern(number):
    return rf"(?<![\w-]){re.escape(number)}(?![\w-])"
