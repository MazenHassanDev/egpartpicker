"""Whether a title names one graphics card, and not another version of it.

Cards differ by a suffix, the memory, "OC" or the colour, and titles go on to describe them at
length. So the start of the title has to name exactly the card, and the rest must not suggest another.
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
OTHER_VERSION = re.compile(r"ti|super|xtx?|gre|plus|v2|evo|btf|lp|low|master|elite|launch")


def read(text):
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
        lowered = re.sub(rf"(?<![\w-]){re.escape(own)}(?![\w-])", " ", lowered)
    start = SEPARATOR.split(lowered, maxsplit=1)[0]
    maker = words(product.manufacturer.replace("-", " "))
    if NOT_ONLY_A_CARD.search(lowered) or words(start)[: len(maker)] != maker:
        return False
    # "ZOTAC GAMING" is the brand, unlike the "GAMING" of other cards' names.
    start = re.sub(r"\bzotac gaming\b", "zotac", start)

    def model(text):
        return read(FILLER.sub(" ", text.replace("™", " ")))

    name_words, name_memory, name_oc, name_white = model(product.name.lower())
    title_words, _, title_oc, _ = model(start)
    _, memory, any_oc, white = read(lowered)
    rest = read(lowered[len(SEPARATOR.split(lowered, maxsplit=1)[0]) :])[0]
    return (
        title_words - set(maker) == name_words
        and memory == name_memory
        and title_oc == name_oc
        # A title whose model leaves "OC" out may still say it later.
        and (name_oc or not any_oc)
        and white == name_white
        and not any(OTHER_VERSION.fullmatch(word) for word in rest - name_words)
    )


def mentions_another_card(title, product, others):
    """Whether the title gives the model number of another card."""
    own = product.part_number.lower()
    for other in others:
        number = other.part_number.strip().lower()
        if is_code(number) and number not in own:
            if re.search(rf"(?<!\w){re.escape(number)}(?!\w)", title.lower()):
                return True
    return False
