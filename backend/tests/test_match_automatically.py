"""A Listing that clearly sells one Product is matched without the maintainer."""

import pytest
from django.core.management import call_command

from catalog.management.commands.add_products import FILES
from catalog.matching import match_automatically
from catalog.models import Category, Listing, Retailer

from .el_badr_site import ASUS_B850M, MSI_H610M, RYZEN_5950X, by_address
from .public_api import offers
from .test_suggest_matches import suggested
from .test_upload_pages import saved, whole_cpu_category

pytestmark = pytest.mark.django_db

PART_NUMBER = "911-7E44-013"
BOARD = {"manufacturer": "MSI", "name": "PRO H610M-S DDR4", "part_number": PART_NUMBER}


@pytest.fixture
def matched(el_badr, maintainer):
    """A Listing that was matched automatically."""
    maintainer.add_product("motherboard", **BOARD)
    el_badr.crawl()
    return by_address(maintainer.listings())[MSI_H610M]


def kinds(maintainer, listing):
    return [decision.decision for decision in maintainer.decisions(listing)]


def test_a_crawl_matches_a_listing_that_meets_every_rule(el_badr, maintainer, client):
    maintainer.add_product("motherboard", **BOARD)

    el_badr.crawl()

    [offer] = offers(client)[PART_NUMBER]
    assert offer["price_egp"] == "3999.00"
    waiting = by_address(maintainer.review_queue())
    assert MSI_H610M not in waiting
    assert len(waiting) == 7


def test_a_failed_crawl_still_matches_what_it_read(el_badr, maintainer, client):
    maintainer.add_product("motherboard", **BOARD)
    el_badr.serve("cpu", status=404)

    report = el_badr.crawl()

    assert not report.successful
    assert len(offers(client)[PART_NUMBER]) == 1


def test_a_product_added_by_hand_is_compared_after_the_next_crawl(el_badr, maintainer, client):
    el_badr.crawl()
    maintainer.add_product("motherboard", **BOARD)
    assert offers(client) == {PART_NUMBER: []}

    el_badr.crawl()

    assert len(offers(client)[PART_NUMBER]) == 1


def test_an_upload_matches_listings_whose_part_number_is_known(el_badr, maintainer, client):
    el_badr.crawl()
    maintainer.add_product("motherboard", **BOARD)

    maintainer.upload(saved("motherboard-1"))

    assert len(offers(client)[PART_NUMBER]) == 1


def test_adding_products_from_files_matches_their_listings(tmp_path, maintainer, client):
    listing = new_listing("AMD Ryzen 5 7600 Processor", "cpu", "100-100001015BOX")
    for name, file in FILES.items():
        (tmp_path / name).write_text(f"{','.join(file.columns)}\n")
    row = dict.fromkeys(FILES["cpus.csv"].columns, "") | {
        "manufacturer": "AMD",
        "name": "Ryzen 5 7600",
        "part_number": "100-100001015BOX",
    }
    with (tmp_path / "cpus.csv").open("a") as file:
        file.write(f"{','.join(row.values())}\n")

    call_command("add_products", tmp_path)

    assert kinds(maintainer, listing) == ["automatic"]


def test_the_decision_is_labelled_and_records_what_was_suggested(matched, maintainer):
    [decision] = maintainer.decisions(matched)

    assert str(decision) == "Matched automatically"
    assert decision.product.part_number == PART_NUMBER
    assert suggested(decision) == [PART_NUMBER]
    page = maintainer.browser.get(f"/admin/catalog/listingreview/{matched.pk}/change/")
    assert "Matched automatically" in page.content.decode()


def test_a_match_is_made_once(matched, el_badr, maintainer):
    el_badr.crawl()

    assert kinds(maintainer, matched) == ["automatic"]


@pytest.mark.parametrize(
    ("decision", "kind"),
    [({}, "returned"), ({"ignored": True}, "ignored"), ({"product": "OTHER"}, "matched")],
)
def test_the_maintainers_correction_is_final(matched, el_badr, maintainer, client, decision, kind):
    maintainer.add_product("motherboard", part_number="OTHER")
    maintainer.review(matched, **decision)

    el_badr.crawl()

    assert kinds(maintainer, matched) == [kind, "automatic"]
    assert offers(client)[PART_NUMBER] == []


def test_a_listing_returned_to_the_queue_stays_there(el_badr, maintainer, client):
    """Although nothing was ever matched automatically."""
    el_badr.crawl()
    listing = by_address(maintainer.listings())[MSI_H610M]
    maintainer.review(listing, ignored=True)
    maintainer.review(listing)
    maintainer.add_product("motherboard", **BOARD)

    el_badr.crawl()

    assert offers(client) == {PART_NUMBER: []}
    assert MSI_H610M in by_address(maintainer.review_queue())


def test_the_queue_can_be_filtered_to_automatic_matches(matched, maintainer):
    maintainer.add_product("motherboard", part_number="OTHER")
    by_hand = by_address(maintainer.listings())[ASUS_B850M]
    maintainer.review(by_hand, product="OTHER")

    assert maintainer.review_queue(review="automatic") == [matched]
    assert len(maintainer.review_queue(review="matched")) == 2

    # From now on it is the maintainer's own Match.
    maintainer.review(matched, product="OTHER")
    assert maintainer.review_queue(review="automatic") == []


def new_listing(title, category, part_number="SAME", page=""):
    return Listing.objects.create(
        retailer=Retailer.objects.get(slug="el-badr"),
        url=f"https://example.com/{page or Listing.objects.count()}",
        title=title,
        category=category,
        part_number=part_number,
    )


def is_matched(listing):
    match_automatically()
    listing.refresh_from_db()
    return listing.product is not None


@pytest.mark.parametrize(
    ("category", "name", "title"),
    [
        ("cpu", "Ryzen 5 3600", "AMD RYZEN 5 3600 3.6 GHz AM4"),
        ("cpu", "Ryzen 3 3200G", "AMD RYZEN 3 3200G 4-Core 3.6 GHz (4.0 GHz Max Boost)"),
        ("cpu", "Ryzen 5 7500X3D", "AMD Ryzen™ 5 7500X3D – 6 Cores, 3D V-Cache, AM5 Socket"),
        ("cpu", "Ryzen 7 5800X3D", "AMD Ryzen 7 5800X 3D Processor"),
        ("cpu", "Ryzen 5 5600 (Tray)", "AMD Ryzen 5 5600 6-Core 12-Thread AM4 Processor – Tray"),
        # It does not say which version it is, so it does not contradict the part number.
        ("cpu", "Ryzen 5 5600T (Tray)", "AMD Ryzen 5 5600T 6-Core Zen 3 Desktop Processor (AM4)"),
        ("cpu", "Ryzen 5 8400F", "AMD Ryzen 5 8400F — Ryzen 5 8000 Series 6-Core (Box Version)"),
        ("motherboard", "PRO B650M-A WIFI", "MSI PRO B650M-A Wi-Fi AM5 Motherboard"),
        # The motherboard chipset alone is not another model.
        ("motherboard", "PRO B650M-A", "MSI PRO B650M-A – AMD B650, M.2, DDR5"),
    ],
)
def test_the_same_model_is_matched(maintainer, category, name, title):
    maintainer.add_product(category, name=name, part_number="same")

    assert is_matched(new_listing(title, category))


@pytest.mark.parametrize(
    ("category", "name", "title"),
    [
        # El Badr gives the 7700 the part number of the 7700X.
        ("cpu", "Ryzen 7 7700X", "AMD Ryzen 7 7700 - 8-Core 4.5 GHz - Socket AM5 - 105W"),
        ("cpu", "Ryzen 7 7700", "AMD Ryzen 7 7700X - 8-Core 4.5 GHz"),
        ("cpu", "Ryzen 7 7700", "AMD Ryzen 7 7700 X 8-Core"),
        ("cpu", "Ryzen 7 5800X", "AMD Ryzen 7 5800X 3D Processor"),
        ("cpu", "Ryzen 5 5600", "AMD Ryzen 5 5600 / 5600X"),
        ("cpu", "Ryzen 5 5600X", "AMD Ryzen 5 5600X / 5600"),
        ("cpu", "Ryzen 5 5600", "AMD Ryzen 7 9800X3D — 8 Cores, DDR5-5600 Memory"),
        ("cpu", "Ryzen 7 5700", "AMD Ryzen 7 5700 X3D 8-Core"),
        ("cpu", "Ryzen 5 7600", "AMD Ryzen 5 7600-X3D"),
        ("cpu", "Ryzen 5 5600", "AMD Ryzen 5 5600 / Ryzen 7 5700X"),
        ("cpu", "Ryzen 5 5600", "AMD Ryzen 5 5600 / Ryzen 7 5700"),
        ("cpu", "Ryzen 5 5600", "AMD Ryzen 5 5600 + Gigabyte B550M K"),
        ("cpu", "Ryzen 5 5600", "AMD Ryzen 5 5600 Processor and Gigabyte B550M K"),
        ("cpu", "Ryzen 5 5600", "AMD Ryzen 5 5600 OEM"),
        ("cpu", "Ryzen 5 5600", "AMD Ryzen 5 5600 (without box)"),
        # The part number in the title is that of the Tray version.
        ("cpu", "Ryzen 5 3600", "AMD Ryzen 5 3600 100-000000031"),
        ("motherboard", "B550M DS3H", "Gigabyte B550M DS3H AC"),
        ("motherboard", "B550M DS3H", "Gigabyte B550M DS3H R2"),
        ("motherboard", "B650M GAMING", "Gigabyte B650M GAMING X"),
        ("motherboard", "PRIME H610M-K", "ASUS PRIME H610M-K D4"),
        ("cpu", "Ryzen 5 5650G", "AMD Ryzen 5 PRO 5650G"),
        ("cpu", "Ryzen 5 PRO 5650G", "AMD Ryzen 5 5650G"),
        ("cpu", "Ryzen 5 7600", "AMD Ryzen 5 7600 TRAY 6-Core"),
        ("cpu", "Ryzen 5 7600 (Tray)", "AMD Ryzen 5 7600 (Box Version)"),
        ("cpu", "Ryzen 7 9850X3D", "AMD Ryzen 7 9850X3D 8-Core MPK – Zen 5"),
        ("motherboard", "PRO B650M-A", "MSI PRO B650M-A WIFI"),
        ("motherboard", "PRO B650M-A WIFI", "MSI PRO B650M-A"),
        ("motherboard", "PRO B650M-A", "MSI PRO B650M-A WiFi 6E"),
        ("motherboard", "PRO B650M", "MSI PRO B650M-A"),
        ("motherboard", "B650 EAGLE", "Gigabyte B650 EAGLE / B650M EAGLE"),
        ("motherboard", "TUF B850M-PLUS WIFI7", "ASUS TUF B850M-PLUS WIFI7 W"),
        ("graphics_card", "RTX 5070 WINDFORCE", "Gigabyte RTX 5070 WINDFORCE OC 12GB"),
        ("graphics_card", "RTX 5070 WINDFORCE", "Gigabyte RTX 5070Ti WINDFORCE"),
        ("case", "LANCOOL 216", "Lian Li LANCOOL 216 White"),
    ],
)
def test_another_model_or_version_stays_in_the_queue(maintainer, category, name, title):
    maintainer.add_product(category, name=name, part_number="SAME")

    assert not is_matched(new_listing(title, category))


def test_a_part_number_that_disagrees_is_not_matched(maintainer):
    maintainer.add_product("cpu", name="Ryzen 5 7600", part_number="SAME")

    assert not is_matched(new_listing("AMD Ryzen 5 7600", "cpu", "DIFFERENT"))


def test_a_part_number_of_two_products_says_nothing(maintainer):
    for manufacturer in ["AMD", "Someone else"]:
        maintainer.add_product(
            "cpu", manufacturer=manufacturer, name="Ryzen 5 7600", part_number="SAME"
        )

    assert not is_matched(new_listing("AMD Ryzen 5 7600", "cpu"))


def test_a_product_of_another_category_is_not_matched(maintainer):
    maintainer.add_product("motherboard", name="B650M-A", part_number="SAME")

    assert not is_matched(new_listing("B650M-A", "cpu"))


def test_a_title_with_another_products_part_number_stays_in_the_queue(maintainer):
    maintainer.add_product("cpu", name="Ryzen 5 5600", part_number="100-100000927BOX")
    maintainer.add_product("cpu", name="Ryzen 5 5600 (Tray)", part_number="100-000000927")

    title = "AMD Ryzen 5 5600 - 100-000000927"
    assert not is_matched(new_listing(title, "cpu", "100-100000927BOX"))


def test_an_upload_matches_a_cpu_by_its_title(maintainer, client):
    maintainer.add_product("cpu", name="Ryzen 9 5950X", part_number="5950X")

    maintainer.upload(*whole_cpu_category())

    assert len(offers(client, "cpu")["5950X"]) == 1
    listing = by_address(maintainer.listings())[RYZEN_5950X]
    assert listing.part_number == ""
    assert kinds(maintainer, listing) == ["automatic"]
    assert len(maintainer.review_queue()) == 4


@pytest.mark.parametrize(
    "decisions",
    [[{"product": "OTHER"}], [{"ignored": True}], [{"ignored": True}, {}]],
    ids=["matched", "ignored", "returned"],
)
def test_an_upload_never_matches_a_decided_cpu_by_its_title(maintainer, client, decisions):
    maintainer.upload(*whole_cpu_category())
    maintainer.add_product("cpu", name="Ryzen 9 5950X", part_number="5950X")
    maintainer.add_product("cpu", name="Another", part_number="OTHER")
    listing = by_address(maintainer.listings())[RYZEN_5950X]
    for decision in decisions:
        maintainer.review(listing, **decision)

    maintainer.upload(*whole_cpu_category())

    assert offers(client, "cpu")["5950X"] == []
    assert "automatic" not in kinds(maintainer, listing)


BY_TITLE = {
    Category.CPU,
    Category.MOTHERBOARD,
    Category.MEMORY,
    Category.GRAPHICS_CARD,
    Category.STORAGE,
    Category.POWER_SUPPLY,
    Category.COOLER,
}


@pytest.mark.parametrize("category", sorted(set(Category.values) - BY_TITLE))
@pytest.mark.parametrize("part_number", ["", " "])
def test_other_categories_are_not_matched_by_title(maintainer, category, part_number):
    maintainer.add_product(category, name="Model 500", part_number="SAME")

    assert not is_matched(new_listing("Model 500", category, part_number))


# What El Badr calls its CPUs, and the part number of the one that the maintainer matched.
CLEAR_TITLES = [
    ("AMD RYZEN 5 3600 3.6 GHz AM4", "100-100000031BOX"),
    (
        "AMD Ryzen 5 3400G Desktop Processor with Radeon RX Vega 11 Graphics – 4-Core/8-Thread, "
        "3.7 GHz Base / 4.2 GHz Boost, AM4 Socket, 65W TDP, Integrated Vega GPU",
        "YD3400C5FHSBX",
    ),
    (
        "AMD Ryzen 3 4100 4-Core, 8-Thread Unlocked Desktop Processor with Wraith Stealth Cooler",
        "100-100000510BOX",
    ),
    (
        "AMD Ryzen 3 4100 4-Core, 8-Thread Unlocked Desktop Processor with Wraith Stealth Cooler "
        "Tray",
        "100-000000510",
    ),
    (
        "AMD Ryzen 5 5500 - Ryzen 5 5000 Series 6-Core Socket AM4 65W Desktop Processor",
        "100-100000457BOX",
    ),
    (
        "AMD Ryzen 5 5600 with Wraith Stealth Fan — Socket AM4 - 6 Cores -12 Threads - Min "
        "Frequency 3.5GHZ- Boost Frequency 4.4GHz/35MB/65W - 100-100000927BOX",
        "100-100000927BOX",
    ),
    ("AMD Ryzen 5 5600 6-Core 12-Thread AM4 Processor – Tray", "100-000000927"),
    ("AMD RYZEN 5 5600X 3.7 GHz AM4", "100-100000065BOX"),
    (
        "AMD Ryzen 5 8400F (4.2 GHz) — Ryzen 5 8000 Series 6-Core, 12-Threads, Socket AM5, "
        "65W Processor | Tray",
        "100-000001591",
    ),
    (
        "AMD Ryzen 5 8600G 4.3GHz AM5 Desktop Processor, 6 Cores & 12 Threads, 5GHz Max Boost "
        "Clock, 6MB L2 & 16MB L3 Cache, AMD Radeon 760M, Dual CH DDR5-5200 Slots 256 GB Max "
        "Memory | 100-100001237BOX",
        "100-100001237BOX",
    ),
    ("AMD RYZEN 7 PRO 4750G 3.6Ghz AM4 (Tray)", "100-000000145"),
    (
        "AMD Ryzen 7 PRO 5750G 3.8 GHz / 4.6 GHz Processor 8-Core16-Threadssocket AM4 65W TRAY",
        "100-000000254",
    ),
    (
        "AMD Ryzen 7 5800X3D 8-core, 16-Thread Desktop Processor with AMD 3D V-Cache Technology",
        "100-100000651WOF",
    ),
    (
        "AMD Ryzen 7 9800X3D — 8 Cores & 16 Threads, 4.7 GHz Base Clock, 5.2 GHz Max Boost, "
        "Socket AM5, 8MB L2 & 96MB L3 Cache, Integrated AMD Radeon Graphics, DDR5-5600 Memory, "
        "AMD 3D V-Cache Technology, Zen 5 Architecture",
        "100-100001084WOF",
    ),
    ("AMD Ryzen 9 9950X3D2 Dual Edition Desktop Processor", "100-100001978WOF"),
    (
        "AMD Ryzen™ 9 9950X3D Gaming and Content Creation Processor – 16-Core, 2nd Gen 3D "
        "V-Cache™ Technology, Unrivaled Performance for Gamers and Creators - Tray - "
        "100-000000719",
        "100-000000719",
    ),
    ("Intel Core i3-10105F 3.7 GHz LGA 1200", "BX8070110105F"),
    (
        "Intel Core Ultra 5 225F Desktop Processor Tray – Core Ultra Series 2, 10 Cores/10 "
        "Threads, 4.9GHz Turbo, 20MB Cache, 65W",
        "AT8076806416",
    ),
    (
        "Intel Core Ultra 7 265KF - Core Ultra 7 (Series 2) Arrow Lake 20-Core (8P+12E), LGA "
        "1851, 125W Desktop Processor - AT8076806410 - TRAY",
        "AT8076806410",
    ),
]


def test_clear_el_badr_titles_are_matched_to_what_the_maintainer_chose(db):
    call_command("add_products")
    listings = [new_listing(title, "cpu", "") for title, _ in CLEAR_TITLES]

    match_automatically()

    for listing in listings:
        listing.refresh_from_db()
    assert [
        (listing.title, listing.product and listing.product.part_number) for listing in listings
    ] == CLEAR_TITLES


@pytest.mark.parametrize(
    "title",
    [
        # Each sells another version than it says, or than a title that says nothing means.
        "AMD Ryzen 5 5500 6-Core 12-Thread AM4 Desktop Processor – Tray",  # MPK
        "AMD Ryzen 5 5600T 6-Core Zen 3 Desktop Processor (AM4)",  # Tray
        "AMD Ryzen 5 9500F Desktop Processor – 6-Core/12-Thread, up to 5 GHz, 32MB L3 Cache, AM5 "
        "Socket, Zen 5 Architecture, 65W TDP, No Integrated Graphics",  # Tray
        "AMD RYZEN 5 PRO 4650G 3.7GHz AM4",  # Tray
        "AMD Ryzen 5 PRO 5650G 3.9 GHz / 4.4 GHz Processor 6-Core 12-Threads socket AM4 65W "
        "TRAY",  # MPK
        "AMD Ryzen 7 9850X3D 8-Core AM5 Desktop Processor MPK – Zen 5, 96MB 3D V-Cache, 5.7GHz "
        "Boost, DDR5-5600, 120W TDP - 100-100001973WOF",  # Boxed
        "Intel Core i7-14700 MPK Processor",  # Only the boxed and Tray ones are Products.
        # Is it that CPU, or a series of them?
        "AMD Ryzen 7 5700X Series 8-Core Socket AM4 65W Desktop Processor",
        # No Product has this model.
        "AMD Ryzen 7 7700 - 8-Core 4.5 GHz - Socket AM5 - 105W Desktop Processor",
        "Thermalright LGA1700-BCF Black 12/13 Generation Intel Anti-Bending Fastener, Bending "
        "Type Pressure Plate, CPU Fixed Fastener, Full-Fitting Fixed Non-Marking Installation, "
        "Standard for Coolers",
    ],
)
def test_unclear_el_badr_titles_stay_in_the_queue(db, title):
    call_command("add_products")

    assert not is_matched(new_listing(title, "cpu", ""))


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Tray"),
        ("Ryzen 5 5600 (Tray)", "AMD Ryzen 5 5600"),
        ("Ryzen 5 5600 (Tray)", "AMD Ryzen 5 5600 Box"),
        ("Ryzen 5 5600 (MPK)", "AMD Ryzen 5 5600 Tray"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor Multi-Pack"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor White"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor OC"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor WIFI"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor & RTX 5070"),
        ("Ryzen 5 5600", "Thermalright Cooler for AMD Ryzen 5 5600"),
        ("Ryzen 5 5600", "CPU Cooler AMD Ryzen 5 5600"),
        ("Ryzen 5 5600", "CPU Liquid Cooler AMD Ryzen 5 5600"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 CPU Cooler"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Gaming PC"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Desktop Computer"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Gaming Desktop 16GB RAM 1TB"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor / RX 6600"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor, 16GB DDR4 3200, 512GB NVMe"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor (Used)"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor - Refurbished"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor Open Box"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor without original box"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor Chip Only"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor Trays"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor Multipacks"),
        # The Tray version's part number, written differently.
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor 100 000000927"),
        ("Ryzen 5 5600", "AMD Ryzen 5 5600 Processor 100000000927"),
        ("Core i5-14400", "Intel Core i5-14400 / i5-12600 Processor"),
        ("Core Ultra 5 225", "Intel Core Ultra 5 225 Processor / Ultra 7 265"),
        ("Ryzen 9 9950X3D2 Dual Edition", "AMD Ryzen 9 9950X3D2 Desktop Processor"),
        # A Tray CPU's part number.
        ("Core i5-14400", "Intel Core i5-14400 Processor CM8071505093012"),
    ],
)
def test_a_title_that_leaves_doubt_stays_in_the_queue(maintainer, name, title):
    maintainer.add_product("cpu", name=name, part_number="SAME")

    assert not is_matched(new_listing(title, "cpu", ""))


@pytest.mark.parametrize("other", ["Ryzen 5 5600", "Ryzen 5 5600 AM4"])
def test_a_title_that_fits_two_products_stays_in_the_queue(maintainer, other):
    maintainer.add_product("cpu", name="Ryzen 5 5600", part_number="ONE")
    maintainer.add_product("cpu", name=other, part_number="TWO")

    assert not is_matched(new_listing("AMD Ryzen 5 5600 AM4", "cpu", ""))


@pytest.mark.parametrize(
    ("name", "title"),
    [
        # All are El Badr's own titles. What follows the model only describes the board.
        (
            "TUF GAMING B850M-PLUS WIFI7",
            "ASUS TUF GAMING B850M-PLUS WIFI7 – AMD AM5 DDR5 Micro-ATX Motherboard, 14+2+1 80A "
            "Power, 4 DIMMs (Up to 8000+MT/s OC), PCIe 5.0 x16, 3x M.2, Wi-Fi 7, 2.5GbE, USB "
            "20Gbps",
        ),
        (
            "ROG STRIX X870-A GAMING WIFI",
            "ASUS ROG STRIX X870-A GAMING WIFI Motherboard – AI Overclocking, AI Cooling II, AI "
            "Networking II, 16+2+2 Power Stages, WiFi 7, Dual USB4 Type-C, PCIe Gen 5, DDR5 "
            "Support, and DIY-Friendly Design for Ultimate Performance",
        ),
        (
            "ROG CROSSHAIR X870E HERO",
            "ASUS ROG CROSSHAIR X870E HERO — AMD X870E AM5 ATX motherboard, Advanced AI PC ready, "
            "18+2+2 power stages, DDR5, PCIe 5.0, 5x M.2",
        ),
        # The same words in another order, or written differently.
        (
            "TUF GAMING B650M-PLUS WIFI",
            "ASUS B650M-PLUS TUF GAMING WIFI — AMD AM5 LGA 1718 mATX Motherboard DDR5",
        ),
        (
            "ROG STRIX B850-F GAMING WIFI7 NEO",
            "ASUS ROG Strix B850-F Gaming WiFi 7 Neo AMD AM5 ATX Motherboard - DDR5, WiFi 7",
        ),
        (
            "B850M GAMING X WIFI6E",
            "Gigabyte B850M GAMING X WF6E M-ATX Motherboard AMD Socket AM5 — AMD B850 Chipset",
        ),
        # Not another version: what the board supports.
        ("B850 EAGLE WIFI6E", "Gigabyte B850 EAGLE WIFI6E - X3D Turbo Mode, AMD AM5, Wi‑Fi 6E"),
        ("B650M H", "GIGABYTE B650M H – AM5 Motherboard, USB4 w/ DP Alt, Aura Sync RGB"),
        ("B650M H", "GIGABYTE B650M H – AM5, Supports Ryzen 9000/8000/7000 Series, up to 128GB"),
        ("X870 MAX GAMING WIFI7 W", "ASUS X870 MAX GAMING WIFI7 (W) ATX Motherboard — AMD AM5"),
        (
            "TUF GAMING B850M-PLUS WIFI7 W",
            "ASUS TUF GAMING B850M-PLUS WIFI7 W – White AMD AM5 DDR5 Micro-ATX Motherboard",
        ),
        ("B650M DS3H", "GIGABYTE B650M DS3H DDR5 AM5 LGA 1718 AMD M-ATX Motherboard"),
        ("X670 AORUS ELITE AX", "GIGABYTE X670 AORUS Elite AX AM5 LGA 1718 AMD Gaming Motherboard"),
        (
            "B550M DS3H AC R2",
            "GIGABYTE B550M DS3H AC R2 Micro-ATX Motherboard - AMD AM4 Socket, Integrated Wi-Fi",
        ),
    ],
)
def test_a_motherboard_is_matched_by_its_title(maintainer, name, title):
    maker = title.split()[0]
    maintainer.add_product("motherboard", manufacturer=maker, name=name, part_number="SAME")

    assert is_matched(new_listing(title, "motherboard", ""))


@pytest.mark.parametrize(
    ("name", "title"),
    [
        # Another version, whichever of the two says more.
        ("TUF GAMING B850M-PLUS WIFI7", "ASUS TUF GAMING B850M-PLUS WIFI7 W – White AMD AM5"),
        ("TUF GAMING B850M-PLUS WIFI7 W", "ASUS TUF GAMING B850M-PLUS WIFI7 – AMD AM5 DDR5"),
        ("TUF GAMING B850M-PLUS WIFI", "ASUS TUF GAMING B850M-PLUS WIFI7 – AMD AM5 DDR5"),
        ("TUF GAMING B850M-PLUS WIFI", "ASUS TUF GAMING B850M-PLUS WIFI 7 – AMD AM5 DDR5"),
        ("PRIME B550M-A", "ASUS PRIME B550M-A WIFI II – AM4 Micro-ATX Motherboard"),
        ("PRIME B850M-K", "ASUS PRIME B850M-K-CSM Micro-ATX Motherboard"),
        ("B850 EAGLE ICE", "GIGABYTE B850 EAGLE WIFI7 ICE ATX Motherboard – AM5 & DDR5"),
        ("X870E AORUS MASTER", "GIGABYTE X870E AORUS MASTER X3D ATX Motherboard – AM5 & DDR5"),
        ("B550M DS3H", "GIGABYTE B550M DS3H R2 Micro-ATX Motherboard – AMD AM4 Socket"),
        ("B850 GAMING PLUS WIFI", "MSI B850 GAMING PLUS WIFI PZ ATX AM5 Motherboard"),
        ("B450M-A PRO MAX", "MSI B450M-A PRO MAX II Motherboard — mATX"),
        ("PRIME B760M-K", "ASUS PRIME B760M-K DDR4 LGA 1700 Motherboard"),
        ("PRIME B760M-K D4", "ASUS PRIME B760M-K DDR4 LGA 1700 Motherboard"),
        # What follows contradicts the model.
        ("PRIME X670-P", "ASUS PRIME X670-P ATX AM5 Motherboard – DDR5, 4× M.2, Wi-Fi 6E"),
        ("X870 MAX GAMING WIFI7", "ASUS X870 MAX GAMING WIFI7 ATX Motherboard, White"),
        ("B850 EAGLE WIFI7", "GIGABYTE B850 EAGLE WIFI7 ATX Motherboard AM5, ICE Edition"),
        # El Badr writes some of these with another kind of hyphen.
        ("PRIME X870-P", "ASUS PRIME X870-P – AMD AM5 ATX Motherboard, 4× M.2, Wi‑Fi 7"),
        ("B850M AORUS ELITE", "GIGABYTE B850M AORUS ELITE – AM5 DDR5, Wi Fi 6E"),
        ("B850M AORUS ELITE", "GIGABYTE B850M AORUS ELITE – AM5 DDR5, Wireless 6E"),
        ("B850M AORUS ELITE", "GIGABYTE B850M AORUS ELITE – AM5 DDR5, 802.11ax"),
        ("X870 GAMING WIFI6", "GIGABYTE X870 GAMING WIFI6 – AM5 DDR5 Motherboard, Wi-Fi 7"),
        ("B550M DS3H", "GIGABYTE B550M DS3H Micro-ATX Motherboard R2 - AM4"),
        ("X870E AORUS MASTER", "GIGABYTE X870E AORUS MASTER – X3D, AM5 DDR5"),
        ("X870E AERO X3D WOOD", "GIGABYTE X870E AERO X3D WOOD Motherboard – Dark Wood"),
        ("B850 GAMING PLUS WIFI", "MSI B850 GAMING PLUS WIFI ATX Motherboard - PZ, AM5"),
        ("PRIME B550M-K", "ASUS PRIME B550M-K Motherboard ARGB - AM4"),
        # Another board, or something else as well.
        ("B650M H", "GIGABYTE B650M H AM5 Motherboard with Ryzen 7600"),
        ("B650M H", "GIGABYTE B650M H AM5 Motherboard with 32GB DDR5 RAM"),
        ("B650M H", "GIGABYTE B650M H AM5 Motherboard (Second Hand)"),
        ("B650 EAGLE", "GIGABYTE B650 EAGLE Motherboard / B650M EAGLE"),
        ("B650 EAGLE", "GIGABYTE B650 EAGLE Motherboard, also B850 EAGLE"),
        ("B650 EAGLE", "GIGABYTE B650 EAGLE Motherboard + 32GB RAM"),
        ("B650 EAGLE", "GIGABYTE B650 EAGLE Motherboard with Ryzen 5 7600"),
        ("B650 EAGLE", "GIGABYTE B650 EAGLE Motherboard and CPU Bundle"),
        ("B650 EAGLE", "GIGABYTE B650 EAGLE AM5 Gaming PC"),
        ("B650 EAGLE", "GIGABYTE B650 EAGLE Motherboard (Used)"),
        ("B650 EAGLE", "GIGABYTE B650 EAGLE Motherboard - Open Box"),
        ("B650 EAGLE", "I/O Shield for GIGABYTE B650 EAGLE Motherboard"),
        # The part number of another version.
        ("PRIME X670-P", "ASUS PRIME X670-P ATX AM5 Motherboard - 90MB1BU0-M0AAY0"),
        ("B850 GAMING PLUS WIFI", "MSI B850 GAMING PLUS WIFI ATX Motherboard 7E56-002R"),
        ("B850 GAMING PLUS WIFI", "MSI B850 GAMING PLUS WIFI ATX Motherboard 911-7E56-030"),
    ],
)
def test_a_motherboard_title_that_leaves_doubt_stays_in_the_queue(maintainer, name, title):
    maker = next(maker for maker in ("ASUS", "GIGABYTE", "MSI") if maker in title)
    maintainer.add_product("motherboard", manufacturer=maker, name=name, part_number="SAME")

    assert not is_matched(new_listing(title, "motherboard", ""))


def test_another_manufacturers_motherboard_stays_in_the_queue(maintainer):
    maintainer.add_product(
        "motherboard", manufacturer="Gigabyte", name="B650 EAGLE", part_number="B650 EAGLE"
    )

    assert not is_matched(new_listing("MSI B650 EAGLE Motherboard", "motherboard", ""))


def test_the_motherboards_own_part_number_in_the_title_is_no_doubt(maintainer):
    maintainer.add_product(
        "motherboard", manufacturer="ASUS", name="PRIME X670-P", part_number="90MB1BU0-M0EAY0"
    )

    title = "ASUS PRIME X670-P ATX AM5 Motherboard – DDR5 - 90MB1BU0-M0EAY0"
    assert is_matched(new_listing(title, "motherboard", ""))


def test_two_motherboards_of_the_same_name_stay_in_the_queue(maintainer):
    for part_number in ("90MB1BU0-M0EAY0", "90MB1BU0-M0AAY0"):
        maintainer.add_product(
            "motherboard", manufacturer="ASUS", name="PRIME X670-P", part_number=part_number
        )

    assert not is_matched(new_listing("ASUS PRIME X670-P AM5 Motherboard", "motherboard", ""))


def test_a_part_number_that_is_the_start_of_the_name_is_not_another_board(maintainer):
    """Gigabyte's part numbers are the names of its motherboards."""
    for name in ("X870E AORUS MASTER", "X870E AORUS MASTER X3D"):
        maintainer.add_product("motherboard", manufacturer="Gigabyte", name=name, part_number=name)

    title = "GIGABYTE X870E AORUS MASTER X3D ATX Motherboard – AM5 & DDR5"
    assert is_matched(new_listing(title, "motherboard", ""))


def test_the_wifi_that_another_version_is_named_after_leaves_doubt(maintainer):
    title = "ASUS TUF GAMING B850M-PLUS WIFI – AMD AM5 DDR5 Motherboard, Wi-Fi 7"
    for name in ("TUF GAMING B850M-PLUS WIFI", "TUF GAMING B850M-PLUS WIFI7"):
        maintainer.add_product("motherboard", manufacturer="ASUS", name=name, part_number=name)

    assert not is_matched(new_listing(title, "motherboard", ""))


RGB_KIT = "Vengeance RGB 32GB (2x16GB) DDR5-6000 CL36 Black"
RGB_TITLE = "CORSAIR VENGEANCE RGB 32GB (2x16GB) DDR5 6000 MT/s CL36 Memory Kit – Black"


@pytest.mark.parametrize(
    ("manufacturer", "name", "title"),
    [
        ("Corsair", RGB_KIT, RGB_TITLE),
        (
            "Corsair",
            "Vengeance RGB 48GB (2x24GB) DDR5-6000 CL36 Black",
            "Corsair Vengeance RGB DDR5-6000MHz 48GB (2x24GB) CL36-44-44-96 Dual-Channel Kit – "
            "PC5-48000, Intel XMP 3.0, Black RGB Desktop Memory",
        ),
        (
            "Corsair",
            "Vengeance 96GB (2x48GB) DDR5-5600 CL40 Black",
            "CORSAIR VENGEANCE 96GB (2x48GB) DDR5 5600 MT/s CL40 Low-Profile Non-RGB Memory Kit "
            "– Black",
        ),
        (
            "Corsair",
            "Vengeance LPX 32GB (2x16GB) DDR4-3200 CL16 Black",
            "Corsair VENGEANCE LPX 32GB (2 x 16GB) DDR4 3200MHz C16 Memory Kit - Black",
        ),
        (
            "Corsair",
            "Dominator Titanium RGB 96GB (2x48GB) DDR5-6600 CL32 White",
            "CORSAIR DOMINATOR TITANIUM RGB 96GB (2x48GB) DDR5 DRAM 6600MT/s CL32 Intel XMP "
            "Memory Kit — White",
        ),
        (
            "G.Skill",
            "Trident Z5 Royal RGB 48GB (2x24GB) DDR5-7200 CL36 Gold",
            "G.Skill Trident Z5 Royal RGB 48GB (2x24GB) DDR5-7200 CL36-46-46-115 1.35V Dual "
            "Channel Desktop Memory Kit, Intel XMP 3.0, Crystalline Light Bar, Electroplated Gold "
            "Heatspreaders",
        ),
        (
            "Kingston",
            "FURY Renegade RGB 64GB (2x32GB) DDR5-6400 CL32 Silver/Black",
            "Kingston FURY Renegade RGB Black 64GB (2x32GB) DDR5-6400 CL32 288-Pin DIMM Kit — Dual "
            "Rank 2Rx8, RGB Lighting with Infrared Sync, Intel XMP 3.0, 1.4V, Silver/Black "
            "Heatspreaders, High Performance Gaming Memory",
        ),
        (
            "TwinMOS",
            "VOLTX 16GB (1x16GB) DDR5-6000 CL36 Black",
            "TwinMOS VOLTX DDR5-6000 CL36 16GB (1x16GB) Desktop RAM – XMP 3.0, EXPO Ready, "
            "1.25V, Black Heatsink",
        ),
        (
            "Team Group",
            "T-Force Delta RGB 64GB (2x32GB) DDR5-6000 CL38 Black",
            "TEAM T-FORCE DELTA RGB DDR5 64GB (2×32GB) Kit – 6000MHz CL38 Black",
        ),
    ],
)
def test_a_memory_kit_is_matched_by_its_title(maintainer, manufacturer, name, title):
    maintainer.add_product("memory", manufacturer=manufacturer, name=name, part_number="ANY")

    assert is_matched(new_listing(title, "memory", ""))


@pytest.mark.parametrize("part_number", ["", "SAME"])
@pytest.mark.parametrize(
    ("name", "title"),
    [
        # One thing differs, and nothing else.
        (RGB_KIT, RGB_TITLE.replace("2x16GB", "1x32GB")),
        (RGB_KIT, RGB_TITLE.replace("32GB (2x16GB)", "64GB (4x16GB)")),
        (RGB_KIT, RGB_TITLE.replace("32GB (2x16GB)", "64GB (2x32GB)")),
        (RGB_KIT, RGB_TITLE.replace("6000", "6400")),
        (RGB_KIT, RGB_TITLE.replace("CL36", "CL30")),
        (RGB_KIT, RGB_TITLE.replace("CL36", "CL30-36-36-76")),
        (RGB_KIT, RGB_TITLE.replace("DDR5", "DDR4")),
        (RGB_KIT, RGB_TITLE.replace("Black", "White")),
        (RGB_KIT, RGB_TITLE.replace("Black", "Cool Gray")),
        (RGB_KIT, RGB_TITLE.replace("RGB", "")),
        (RGB_KIT, RGB_TITLE.replace("RGB", "Non-RGB")),
        (RGB_KIT, RGB_TITLE.replace("VENGEANCE RGB", "VENGEANCE RGB RS")),
        (RGB_KIT, RGB_TITLE.replace("– Black", "– Cherry Blossom Black")),
        (RGB_KIT.replace("RGB ", ""), RGB_TITLE),
        (RGB_KIT.replace("RGB ", ""), RGB_TITLE.replace("RGB ", "") + ", RGB Lighting"),
        (RGB_KIT + " AMD EXPO", RGB_TITLE),
        # Laptop and server memory, and more than memory.
        (RGB_KIT, RGB_TITLE.replace("Memory Kit", "SO-DIMM Laptop Memory")),
        (RGB_KIT, RGB_TITLE.replace("Memory Kit", "ECC Registered DIMM Kit")),
        (RGB_KIT, RGB_TITLE + " + Gigabyte B850M"),
        (RGB_KIT, RGB_TITLE + " – Used"),
        # It gives the part number of something else.
        (RGB_KIT, RGB_TITLE + " (CMH32GX5M2E6000C36)"),
        # Two latencies, so it is not clear which one is meant.
        (RGB_KIT, RGB_TITLE + ", JEDEC CL40"),
    ],
)
def test_another_memory_kit_stays_in_the_queue(maintainer, part_number, name, title):
    maintainer.add_product("memory", manufacturer="Corsair", name=name, part_number="SAME")

    assert not is_matched(new_listing(title, "memory", part_number))


@pytest.mark.parametrize(
    "title",
    [
        RGB_TITLE.replace(" – Black", ""),
        RGB_TITLE.replace(" (2x16GB)", ""),
        RGB_TITLE.replace(" CL36", ""),
        RGB_TITLE.replace(" 6000 MT/s", ""),
        RGB_TITLE.replace("CORSAIR ", ""),
        RGB_TITLE.replace("CORSAIR", "Lexar"),
        "Case for " + RGB_TITLE,
    ],
)
def test_a_memory_title_that_leaves_something_out_needs_a_part_number(maintainer, title):
    maintainer.add_product("memory", manufacturer="Corsair", name=RGB_KIT, part_number="SAME")

    assert not is_matched(new_listing(title, "memory", ""))


KINGSTON_RGB = "FURY Beast RGB 16GB (1x16GB) DDR5-6000 CL30 Black"


@pytest.mark.parametrize(
    ("manufacturer", "name", "part_number", "title"),
    [
        # Neither says that it has RGB, or how many modules there are.
        (
            "Kingston",
            KINGSTON_RGB,
            "KF560C30BBA-16",
            "Kingston FURY Beast DDR5 6000MHz 16GB CL30 Desktop Memory – Intel XMP 3.0 & AMD EXPO "
            "Ready (KF560C30BBA-16)",
        ),
        (
            "Kingston",
            "FURY Beast RGB 64GB (2x32GB) DDR4-3200 CL16 Black",
            "KF432C16BB2AK2/64",
            "Kingston FURY Beast RGB 64GB (2x32GB) DDR4 3200MT/s CL16 Desktop Memory - Intel XMP "
            "- AMD Ryzen Compatible - Plug N Play - KF432C16BB2AK2/64",
        ),
        (
            "ADATA",
            "Premier 64GB (1x64GB) DDR5-5600 CL46",
            "AD5U560064G-S",
            "ADATA AD5U560064G-S 64GB DDR5 5600 MT/s CL46 U-DIMM Desktop Memory",
        ),
        (
            "Team Group",
            "T-Force Delta RGB 8GB (1x8GB) DDR4-3200 CL16 Black",
            "TF3D48G3200HC16C01",
            "TEAMGROUP 8GB (1X8GB) DDR4 3200MHZ —T-Force Delta RGB Series Black Gaming Desktop "
            "Memory - TF3D48G3200HC16C01",
        ),
    ],
)
def test_a_part_number_in_a_memory_title_settles_what_it_leaves_out(
    maintainer, manufacturer, name, part_number, title
):
    maintainer.add_product("memory", manufacturer=manufacturer, name=name, part_number=part_number)
    # Otherwise the same, so without the part number it would not be clear.
    maintainer.add_product(
        "memory", manufacturer=manufacturer, name=name, part_number=f"{part_number}X"
    )

    assert is_matched(new_listing(title, "memory", ""))


def test_a_part_number_in_a_memory_title_does_not_excuse_another_capacity(maintainer):
    maintainer.add_product(
        "memory",
        manufacturer="Team Group",
        name="T-Force Delta RGB 8GB (1x8GB) DDR4-3200 CL16 Black",
        part_number="TF3D48G3200HC16C01",
    )

    title = (
        "TEAMGROUP 16GB (1X16GB) DDR4 3200MHZ —T-Force Delta RGB Series Black Gaming Desktop "
        "Memory - TF3D48G3200HC16C01"
    )
    assert not is_matched(new_listing(title, "memory", ""))


def test_two_memory_kits_of_the_same_name_stay_in_the_queue(maintainer):
    for part_number in ("CMH32GX5M2B6000C36", "CMH32GX5M2E6000C36K"):
        maintainer.add_product(
            "memory", manufacturer="Corsair", name=RGB_KIT, part_number=part_number
        )

    assert not is_matched(new_listing(RGB_TITLE, "memory", ""))


def test_expo_in_a_memory_title_is_a_doubt_when_another_version_is_named_after_it(maintainer):
    title = RGB_TITLE.replace("–", "– AMD EXPO,")
    maintainer.add_product("memory", manufacturer="Corsair", name=RGB_KIT, part_number="XMP")
    other = RGB_KIT.replace("Black", "Grey AMD EXPO")
    maintainer.add_product("memory", manufacturer="Corsair", name=other, part_number="EXPO")

    assert not is_matched(new_listing(title, "memory", ""))
    assert is_matched(new_listing(RGB_TITLE, "memory", ""))


def test_a_short_memory_name_is_matched_by_the_retailers_part_number(maintainer):
    maintainer.add_product(
        "memory", manufacturer="Kingston", name="FURY Beast 32GB", part_number="SAME"
    )

    assert is_matched(new_listing("Kingston FURY Beast 32GB DDR5 6000MHz CL30", "memory"))


def test_a_memory_name_without_a_model_needs_a_part_number(maintainer):
    """Lexar's plain modules have no name, so the numbers alone could be those of another series."""
    maintainer.add_product(
        "memory",
        manufacturer="Lexar",
        name="16GB (1x16GB) DDR4-3200 CL22",
        part_number="LD4AU016G-B3200GSST",
    )
    title = "Lexar 16GB (1x16GB) DDR4 3200 MHz CL22 Desktop Memory"

    assert not is_matched(new_listing(f"{title} – THOR", "memory", ""))
    assert is_matched(new_listing(f"{title} LD4AU016G-B3200GSST", "memory", ""))


KINGSTON_KIT = "FURY Beast RGB 64GB (2x32GB) DDR5-6000 CL36 Black AMD EXPO"
DELTA_MODULE = "T-Force Delta RGB 16GB (1x16GB) DDR4-3200 CL16 Black"


@pytest.mark.parametrize(
    ("manufacturer", "name", "part_number", "title"),
    [
        (
            "TEAMGROUP",
            DELTA_MODULE,
            "TF3D416G3200HC16C01",
            "TEAMGROUP T-Force Delta RGB 16GB (2x8) DDR4 3200MHz CL16 Black TF3D416G3200HC16C01",
        ),
        (
            "TEAMGROUP",
            DELTA_MODULE,
            "TF3D416G3200HC16C01",
            "TEAMGROUP T-Force Delta RGB 16GB Dual Channel Kit DDR4 3200MHz TF3D416G3200HC16C01",
        ),
        (
            "Corsair",
            "Vengeance RGB 48GB (2x24GB) DDR5-6000 CL36 Black",
            "CMH48GX5M2E6000C36",
            "Corsair Vengeance RGB 48GB DDR5 CAS Latency 30 Black CMH48GX5M2E6000C36",
        ),
        (
            "Acer",
            "UD200 16GB (1x16GB) DDR5-5600 CL46",
            "BL.9BWWA.422",
            "Acer UD200 16GB (1x16GB) DDR5-5600 CL46, Part No. BL.9BWWA.419",
        ),
        (
            "Kingston",
            KINGSTON_KIT,
            "KF560C36BBEAK2-64",
            "RAM heatsink for Kingston KF560C36BBEAK2-64",
        ),
        (
            "Kingston",
            KINGSTON_KIT,
            "KF560C36BBEAK2-64",
            "Crucial 64GB DDR5 6000MT/s CL36, replaces KF560C36BBEAK2-64",
        ),
        (
            "Lexar",
            "16GB (1x16GB) DDR4-3200 CL22",
            "LD4AU016G-B3200GSST",
            "Lexar THOR 16GB DDR4 3200 CL22 LD4AU016G-B3200GSST",
        ),
    ],
)
def test_a_part_number_in_a_memory_title_does_not_excuse_a_contradiction(
    maintainer, manufacturer, name, part_number, title
):
    maintainer.add_product("memory", manufacturer=manufacturer, name=name, part_number=part_number)

    assert not is_matched(new_listing(title, "memory", ""))


@pytest.mark.parametrize(
    "description",
    [
        "SO DIMM Memory",
        "for Laptops",
        "for Servers",
        "262-pin",
        "Gen2",
        "Refurb",
        "pack of 2",
        "with Gigabyte B850M motherboard",
    ],
)
def test_a_doubt_in_the_description_of_a_memory_kit_leaves_it_in_the_queue(maintainer, description):
    maintainer.add_product("memory", manufacturer="Corsair", name=RGB_KIT, part_number="ANY")

    assert not is_matched(new_listing(f"{RGB_TITLE} {description}", "memory", ""))


def test_a_memory_title_without_expo_is_a_doubt_when_the_same_kit_has_an_expo_version(maintainer):
    name = "FURY Beast RGB 16GB (1x16GB) DDR5-6000 CL30 Black"
    for version, number in ((name, "KF560C30BBA-16"), (f"{name} AMD EXPO", "KF560C30BBEA-16")):
        maintainer.add_product("memory", manufacturer="Kingston", name=version, part_number=number)

    assert not is_matched(new_listing(f"Kingston {name}", "memory", ""))
    assert is_matched(new_listing(f"Kingston {name} KF560C30BBA-16", "memory", ""))


@pytest.mark.parametrize("latency", ["CAS Latency 36", "CAS 36", "CAS Latency: CL36-44-44-96"])
def test_the_latency_of_a_memory_kit_can_be_written_out(maintainer, latency):
    maintainer.add_product("memory", manufacturer="Corsair", name=RGB_KIT, part_number="ANY")
    title = f"Corsair Vengeance RGB 32GB (2x16GB) DDR5 6000MHz {latency} Black"

    assert is_matched(new_listing(title, "memory", ""))


def add_card(maintainer, manufacturer, name, part_number="ANY"):
    maintainer.add_product(
        "graphics_card", manufacturer=manufacturer, name=name, part_number=part_number
    )


DUAL_TI = "Dual RTX 5060 Ti 16GB OC"
DUAL_TI_TITLE = (
    "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 OC Edition Graphics Card — 2.5-Slot, PCIe 5.0, "
    "4608 CUDA Cores, 2632 MHz OC Clock, 28 Gbps Memory Speed, 128-bit Memory Interface"
)


@pytest.mark.parametrize(
    ("manufacturer", "name", "title"),
    [
        ("ASUS", DUAL_TI, DUAL_TI_TITLE),
        (
            "ASUS",
            "Dual RTX 5060 Ti 16GB OC White",
            "ASUS Dual GeForce RTX 5060 Ti OC 16GB White Edition – GDDR7, PCIe 5.0, 2.5-Slot",
        ),
        (
            "ASUS",
            "Dual RTX 3050 6GB OC",
            "ASUS Dual GeForce RTX 3050 OC Edition 6GB GDDR6 Graphics Card PCI Express 4.0 - "
            "90YV0K60-M0NA00",
        ),
        (
            "MSI",
            "RTX 3050 VENTUS 2X 8GB OC",
            "MSI GeForce RTX 3050 Ventus 2X 8G OC GDDR6 PCI Express 4.0 Graphic Card",
        ),
        (
            "Gigabyte",
            "RTX 5060 EAGLE OC ICE 8GB",
            "GIGABYTE GeForce RTX 5060 EAGLE OC ICE 8G GDDR7 Graphics Card – White",
        ),
        (
            "PNY",
            "RTX 5060 ARGB EPIC-X RGB Triple Fan 8GB OC",
            "PNY GeForce RTX 5060 8GB ARGB EPIC-X RGB Overclocked Triple-Fan Graphics Card – 3840 "
            "CUDA Cores, GDDR7 28 Gbps",
        ),
        (
            "Zotac",
            "Twin Edge RTX 5060 Ti 16GB OC White",
            "ZOTAC GAMING GeForce RTX 5060 Ti 16GB GDDR7 Twin Edge OC White Edition",
        ),
        (
            "XFX",
            "SPEEDSTER MERC 310 RX 7900 XT 20GB",
            "XFX RX 7900 XT SPEEDSTER MERC 310 AMD Radeon™ 20G GDDR6",
        ),
        (
            "ASUS",
            "Prime RTX 5070 12GB OC",
            "ASUS Prime GeForce RTX 5070 OC Edition 12GB GDDR7 – SFF-Ready, NVIDIA Blackwell "
            "Architecture, DLSS 4",
        ),
    ],
)
def test_a_graphics_card_is_matched_by_its_title(maintainer, manufacturer, name, title):
    add_card(maintainer, manufacturer, name)

    assert is_matched(new_listing(title, "graphics_card", ""))


@pytest.mark.parametrize("part_number", ["", "SAME"])
@pytest.mark.parametrize(
    ("name", "title"),
    [
        # Only the Chipset suffix, memory, OC or colour differs.
        (DUAL_TI, DUAL_TI_TITLE.replace("5060 Ti", "5060")),
        (DUAL_TI.replace(" Ti", ""), DUAL_TI_TITLE),
        (DUAL_TI, DUAL_TI_TITLE.replace("16GB", "8GB")),
        (DUAL_TI, DUAL_TI_TITLE.replace(" OC Edition", "")),
        (DUAL_TI.replace(" OC", ""), DUAL_TI_TITLE),
        (DUAL_TI, DUAL_TI_TITLE.replace("OC Edition", "White OC Edition")),
        (DUAL_TI + " White", DUAL_TI_TITLE),
        (DUAL_TI, DUAL_TI_TITLE + ", White"),
        # Another version, or more than the card.
        (DUAL_TI, DUAL_TI_TITLE.replace("Dual", "Dual EVO")),
        (DUAL_TI, DUAL_TI_TITLE.replace("Dual", "Prime")),
        (DUAL_TI, DUAL_TI_TITLE + " + ASUS PRIME B850M-K"),
        (DUAL_TI, DUAL_TI_TITLE + " – Used"),
        (DUAL_TI, "Bracket for " + DUAL_TI_TITLE),
        (DUAL_TI, DUAL_TI_TITLE.replace("16GB ", "")),
        (DUAL_TI, DUAL_TI_TITLE + " - V3"),
        (DUAL_TI, DUAL_TI_TITLE + " (Rev 2.0)"),
        (DUAL_TI, DUAL_TI_TITLE + " - LHR"),
        (DUAL_TI, DUAL_TI_TITLE + ", Pink"),
        (DUAL_TI, DUAL_TI_TITLE + " - Black Edition"),
        (DUAL_TI, DUAL_TI_TITLE + " - Dhahab Edition"),
        (DUAL_TI, DUAL_TI_TITLE + " - LC Liquid Cooled"),
    ],
)
def test_another_graphics_card_stays_in_the_queue(maintainer, part_number, name, title):
    add_card(maintainer, "ASUS", name, "SAME")

    assert not is_matched(new_listing(title, "graphics_card", part_number))


def test_a_graphics_card_title_with_another_model_number_stays_in_the_queue(maintainer):
    add_card(maintainer, "PNY", "RTX 5080 Triple Fan 16GB OC", "VCG508016TFXPB1-O")
    add_card(maintainer, "PNY", "RTX 5080 ARGB Triple Fan 16GB OC", "VCG508016TFXXPB1-O")

    title = "PNY GeForce RTX 5080 16GB OC Triple Fan VCG508016TFXXPB1-O"
    assert not is_matched(new_listing(title, "graphics_card", ""))


def test_the_plain_model_number_is_not_part_of_the_oc_one(maintainer):
    add_card(maintainer, "PNY", "RTX 5080 Triple Fan 16GB", "VCG508016TFXPB1")
    add_card(maintainer, "PNY", "RTX 5080 Triple Fan 16GB OC", "VCG508016TFXPB1-O")

    title = "PNY GeForce RTX 5080 16GB OC Triple Fan (VCG508016TFXPB1)"
    assert not is_matched(new_listing(title, "graphics_card", ""))


@pytest.mark.parametrize(
    ("manufacturer", "name", "title", "page"),
    [
        (
            "ASUS",
            "ProArt RTX 5090 32GB",
            "ASUS ProArt RTX 5090 32GB – NVIDIA Blackwell, PCIe 5.0, HDMI 2.1b & DP 2.1b",
            "asus-proart-rtx5090-o32g-32gb-gddr7-graphics-card",
        ),
        (
            "MSI",
            "RTX 5070 VANGUARD SOC 12GB",
            "MSI GeForce RTX 5070 12G VANGUARD SOC Graphics Card",
            "msi-geforce-rtx-5070-12g-vanguard-soc-launch-edition",
        ),
        (
            "ASUS",
            "Dual RTX 5060 8GB OC",
            "ASUS Dual GeForce RTX 5060 8GB GDDR7 OC Edition",
            "asus-dual-geforce-rtx-5060-white-oc-edition-8gb-gddr7",
        ),
    ],
)
def test_an_address_that_names_another_version_leaves_doubt(
    maintainer, manufacturer, name, title, page
):
    add_card(maintainer, manufacturer, name)

    assert not is_matched(new_listing(title, "graphics_card", "", page=page))
    assert is_matched(new_listing(title, "graphics_card", ""))


def test_an_address_that_leaves_the_version_out_is_no_doubt(maintainer):
    add_card(maintainer, "ASUS", "Prime RTX 5070 Ti 16GB OC")

    title = "ASUS PRIME GeForce RTX 5070 Ti 16GB GDDR7 OC Edition – 2.5-Slot Design, PCIe 5.0"
    page = "asus-prime-geforce-rtx-5070-ti"
    assert is_matched(new_listing(title, "graphics_card", "", page=page))


def test_a_model_number_that_is_part_of_the_cards_own_is_not_another(maintainer):
    add_card(maintainer, "PNY", "RTX 5080 Triple Fan 16GB", "VCG508016TFXPB1")
    add_card(maintainer, "PNY", "RTX 5080 Triple Fan 16GB OC", "VCG508016TFXPB1-O")

    title = "PNY GeForce RTX 5080 16GB OC Triple Fan VCG508016TFXPB1-O"
    assert is_matched(new_listing(title, "graphics_card", ""))


def test_a_cards_name_in_a_longer_part_number_is_not_another_card(maintainer):
    # MSI's part numbers are the names, so the plain one is also in that of the white one.
    add_card(maintainer, "MSI", "RTX 5060 VENTUS 2X OC 8GB", "GeForce RTX 5060 8G VENTUS 2X OC")
    add_card(
        maintainer,
        "MSI",
        "RTX 5060 VENTUS 2X OC 8GB White",
        "GeForce RTX 5060 8G VENTUS 2X OC WHITE",
    )

    title = "MSI GeForce RTX 5060 8G VENTUS 2X OC WHITE Graphics Card"
    assert is_matched(new_listing(title, "graphics_card", ""))


def add_drive(maintainer, manufacturer, name, connection="M.2", part_number="ANY"):
    maintainer.add_product(
        "storage",
        manufacturer=manufacturer,
        name=name,
        part_number=part_number,
        connection=connection,
    )


# As El Badr writes them.
NS100_TITLE = 'Lexar NS100 128GB 2.5" SATA III Internal SSD'
SN850X_TITLE = (
    "Western Digital WD_BLACK SN850X 1TB with Heatsink NVMe PCIe 4.0 x4 M.2 2280 SSD — TLC 3D "
    "NAND, 7,300 MB/s Read, 6,300 MB/s Write, Advanced Thermal Management, DirectStorage Support, "
    "Compatible with Windows 10+ & PS5, Black"
)
PRO_9100_TITLE = (
    "Samsung 9100 PRO M.2 1TB PCIe 5.0 NVMe SSD — 14,700 MB/s Sequential Read, 13,300 MB/s "
    "Sequential Write, Samsung V-NAND TLC, 1GB LPDDR4X Cache, MZ-VAP1T0 Model"
)


@pytest.mark.parametrize(
    ("manufacturer", "name", "connection", "part_number", "title"),
    [
        ("Lexar", "NS100 128GB", "SATA", "A", NS100_TITLE),
        (
            "WD",
            "Black SN850X 4TB with Heatsink",
            "M.2",
            "A",
            # "Ultra-Fast" is not another model.
            "Western Digital WD_BLACK SN850X 4TB with Heatsink NVMe PCIe 4.0 x4 M.2 2280 SSD — "
            "Ultra-Fast TLC 3D NAND, 7,300 MB/s Read, 6,600 MB/s Write, Advanced Thermal "
            "Management, DirectStorage Support, Compatible with Windows 10+ & PS5, 3-Year "
            "Warranty, Black",
        ),
        ("WD", "Black SN850X 1TB with Heatsink", "M.2", "A", SN850X_TITLE),
        # The start of the part number, and a cache that is not another capacity.
        ("Samsung", "9100 PRO 1TB", "M.2", "MZ-VAP1T0BW", PRO_9100_TITLE),
        (
            "WD",
            "Green SN3000 1TB",
            "M.2",
            "WDS100T4G0E",
            "WD Green SN3000 1TB NVMe SSD – M.2 2280, PCIe Gen4 x4, up to 5000MB/s Read, "
            "4200MB/s Write (WDS100T4G0E-00CPS0)",
        ),
        (
            "Samsung",
            "990 PRO 2TB",
            "M.2",
            "MZ-V9P2T0BW",
            "Samsung SSD 990 Pro 2TB NVMe M.2 Pcle 4.0, Internal SSD — Read Speed up to "
            "7450MB/s, Intelligent Heat Management with Nickel Coating, MZ-V9P2T0BW",
        ),
        (
            "Gigabyte",
            "AORUS Gen5 14000 1TB",
            "M.2",
            "A",
            "GIGABYTE AORUS Gen5 14000 SSD 1TB – M.2 2280 NVMe 2.0 PCIe 5.0",
        ),
        (
            "WD",
            "Black SN850P 4TB with Heatsink",
            "M.2",
            "A",
            "WD_BLACK SN850P NVMe SSD for PS5 – 4TB M.2 2280 with PS5-Optimized Heatsink",
        ),
        (
            "Seagate",
            "IronWolf 2TB",
            "SATA",
            "ST2000VN003",
            "Seagate IronWolf ST2000VN003 2TB NAS HDD – 7200 RPM, 256MB Cache",
        ),
        (
            "Seagate",
            "SkyHawk AI 24TB",
            "SATA",
            "A",
            "Seagate SkyHawk AI 24TB Internal Surveillance HDD – 7200 RPM, CMR & ImagePerfect AI",
        ),
        (
            "SanDisk",
            "Optimus 5100 1TB",
            "M.2",
            "A",
            "SanDisk Optimus 5100 1TB NVMe SSD – PCIe Gen 4.0 x4 M.2 2280",
        ),
    ],
)
def test_a_storage_drive_is_matched_by_its_title(
    maintainer, manufacturer, name, connection, part_number, title
):
    add_drive(maintainer, manufacturer, name, connection, part_number)

    assert is_matched(new_listing(title, "storage", ""))


@pytest.mark.parametrize(
    ("name", "connection", "title"),
    [
        # Another capacity.
        ("NS100 256GB", "SATA", NS100_TITLE),
        # Another model.
        ("NM100 128GB", "SATA", NS100_TITLE),
        ("NS100 Pro 128GB", "SATA", NS100_TITLE),
        ("NS100 128GB", "SATA", NS100_TITLE.replace("NS100", "NS100 Pro")),
        ("NS100 128GB", "SATA", NS100_TITLE + " – Pro Edition"),
        # With and without a heatsink.
        ("NS100 128GB with Heatsink", "SATA", NS100_TITLE),
        ("NS100 128GB", "SATA", NS100_TITLE + " with Heatsink"),
        # Another connection.
        ("NS100 128GB", "M.2", NS100_TITLE),
        ("NS100 128GB", "M.2 SATA", NS100_TITLE),
        ("NS100 128GB", "SATA", "Lexar NS100 128GB M.2 SSD"),
        ("NS100 128GB", "SATA", "Lexar NS100 128GB NVMe SSD"),
        # Packed differently, used, portable, or more than a drive.
        ("NS100 128GB", "SATA", NS100_TITLE + " Tray"),
        ("NS100 128GB", "SATA", NS100_TITLE + " – Used"),
        ("NS100 128GB", "SATA", "Lexar NS100 128GB Portable SSD"),
        ("NS100 128GB", "SATA", NS100_TITLE + " + USB Enclosure"),
        # Not what is sold, or not clear.
        ("NS100 128GB", "SATA", "Cable for " + NS100_TITLE),
        ("NS100 128GB", "SATA", NS100_TITLE.replace("128GB ", "")),
        ("NS100 128GB", "SATA", NS100_TITLE + " / 256GB"),
        ("NS100 128GB", "SATA", NS100_TITLE + " (LNS100-256RBNA)"),
    ],
)
def test_another_storage_drive_stays_in_the_queue(maintainer, name, connection, title):
    add_drive(maintainer, "Lexar", name, connection, "LNS100-128RBNA")

    assert not is_matched(new_listing(title, "storage", ""))


def test_a_title_that_says_no_heatsink_is_of_the_bare_drive(maintainer):
    add_drive(maintainer, "WD", "Black SN8100 1TB", part_number="WDS100T1X0M-00CMT0")
    add_drive(maintainer, "WD", "Black SN8100 1TB with Heatsink", part_number="WDS100T1XHM")
    listing = new_listing(
        "WD_BLACK SN8100 1TB NVMe SSD – PCIe 5.0 x4 (Gen 5), M.2 2280, Up to 14,900 MB/s Read, "
        "No Heatsink (WDS100T1X0M-00CMT0)",
        "storage",
        "",
    )

    assert is_matched(listing)
    assert listing.product.name == "Black SN8100 1TB"


def test_two_drives_of_the_same_model_stay_in_the_queue(maintainer):
    add_drive(maintainer, "WD", "Blue SA510 1TB", "SATA", "WDS100T3B0A")
    add_drive(maintainer, "WD", "Blue SA510 1TB", "SATA", "WDS100T5B0A")

    assert not is_matched(new_listing("WD Blue SA510 1TB SATA SSD", "storage", ""))


def test_a_drive_is_not_matched_to_another_capacity_by_the_retailers_part_number(maintainer):
    add_drive(maintainer, "Lexar", "NS100 256GB", "SATA", "SAME")

    assert not is_matched(new_listing(NS100_TITLE, "storage", "SAME"))


@pytest.mark.parametrize(
    "ending",
    [
        "with Heat Spreader",
        "Heatsink Compatible",
        "Fits under your motherboard heatsink",
        "HS",
        "SAS 12Gb/s",
        "(mSATA)",
        "USB 3.2",
        "Recertified",
        "(Pulled)",
        "OEM",
        "2 Pack",
        "Heatsink sold separately",
        "Optional Heatsink",
        "Heatsink: N/A",
        "Heatsink is available",
        "Pre-owned",
        "Like New",
        "Second-hand",
        "Open-box",
    ],
)
@pytest.mark.parametrize("name", ["NS100 128GB", "NS100 128GB with Heatsink"])
def test_a_doubt_about_a_storage_drive_leaves_it_in_the_queue(maintainer, name, ending):
    add_drive(maintainer, "Lexar", name, "")

    assert not is_matched(new_listing(f"Lexar NS100 128GB SSD – {ending}", "storage", ""))


@pytest.mark.parametrize(
    "ending",
    [
        "Heatsink not included",
        "(Non Heatsink)",
        "Non-Heatsink",
        "Heatsink: No",
        "No Heat-sink",
        "w/o Heatsink",
        "Without any Heatsink",
        "Excluding Heatsink",
        "Does not include a Heatsink",
        "Heatsink-less",
        "Heatsinkless",
    ],
)
def test_the_ways_a_title_says_a_drive_has_no_heatsink(maintainer, ending):
    add_drive(maintainer, "Lexar", "NS100 128GB with Heatsink", "", "A")
    add_drive(maintainer, "Lexar", "NS100 128GB", "", "B")
    listing = new_listing(f"Lexar NS100 128GB SSD – {ending}", "storage", "")

    assert is_matched(listing)
    assert listing.product.name == "NS100 128GB"


@pytest.mark.parametrize("ending", ["with Heatsinks", "Heat-sink", "Integrated Heat Sink"])
def test_the_ways_a_title_says_a_drive_has_a_heatsink(maintainer, ending):
    add_drive(maintainer, "Lexar", "NS100 128GB with Heatsink", "", "A")
    add_drive(maintainer, "Lexar", "NS100 128GB", "", "B")
    listing = new_listing(f"Lexar NS100 128GB SSD – {ending}", "storage", "")

    assert is_matched(listing)
    assert listing.product.name == "NS100 128GB with Heatsink"


@pytest.mark.parametrize(
    ("manufacturer", "name", "title"),
    [
        (
            "MSI",
            "RTX 5070 VENTUS 2X OC 12GB",
            "MSI GeForce RTX 5070 12G VENTUS 2X OC 12GB GDDR7 192-bit PCIe 5.0 Graphics Card",
        ),
        (
            "ASUS",
            "Dual RTX 5060 Ti 16GB OC White",
            "ASUS Dual GeForce RTX 5060 Ti 16GB GDDR7 White OC Edition — PCIe 5.0, 28 Gbps, "
            "128-bit, 3x DP 2.1 + 1x HDMI 2.1, 2.5‑slot",
        ),
        (
            "Gigabyte",
            "RTX 3050 WINDFORCE OC V2 6GB",
            "GIGABYTE GeForce RTX 3050 WINDFORCE OC V2 6G — 6GB GDDR6, 96‑bit, 2× HDMI 2.1 + "
            "2× DP 1.4a, dual‑fan",
        ),
        (
            "MSI",
            "RTX 5060 Ti SHADOW 2X OC PLUS 16GB",
            "MSI GeForce RTX 5060 Ti 16G SHADOW 2X OC PLUS 16GB GDDR7 — PCIe Gen 5 x16 (x8 used)",
        ),
    ],
)
def test_a_cards_memory_bus_and_ports_say_nothing_about_its_version(
    maintainer, manufacturer, name, title
):
    add_card(maintainer, manufacturer, name)

    assert is_matched(new_listing(title, "graphics_card", ""))


@pytest.mark.parametrize(
    "ending",
    [
        " - Noctua Edition",
        " - Hatsune Miku Edition",
        " – Backplate Only",
        " + HDMI 2.1 Cable",
        " + 1x HDMI Cable",
        " (DUAL-RTX5060TI-O16G-EVO)",
        " (PRIME-RTX5060TI-O16G)",
    ],
)
def test_the_end_of_a_title_can_name_another_graphics_card(maintainer, ending):
    add_card(maintainer, "ASUS", DUAL_TI, "DUAL-RTX5060TI-O16G")

    assert is_matched(new_listing(DUAL_TI_TITLE, "graphics_card", ""))
    assert not is_matched(new_listing(DUAL_TI_TITLE + ending, "graphics_card", ""))


def test_a_model_number_of_a_card_that_is_not_a_product_stays_in_the_queue(maintainer):
    add_card(maintainer, "Gigabyte", "RTX 5070 WINDFORCE OC SFF 12GB", "GV-N5070WF3OC-12GD")
    title = "GIGABYTE GeForce RTX 5070 WINDFORCE OC SFF 12G"

    assert is_matched(new_listing(f"{title} (GV-N5070WF3OC-12GD)", "graphics_card", ""))
    assert not is_matched(new_listing(f"{title} (GV-N5070WF3OCV2-12GD)", "graphics_card", ""))


def test_a_cards_own_model_number_can_have_a_space(maintainer):
    add_card(maintainer, "Gigabyte", "RTX 5060 EAGLE OC ICE 8GB", "GV-N5060EAGLEOC ICE-8GD")
    title = (
        "GIGABYTE GeForce RTX 5060 EAGLE OC ICE 8G GDDR7 Graphics Card – White "
        "(GV-N5060EAGLEOC ICE-8GD)"
    )

    assert is_matched(new_listing(title, "graphics_card", ""))


def test_a_description_that_fits_a_longer_name_stays_in_the_queue(maintainer):
    title = "PNY GeForce RTX 5080 16GB OC Triple Fan – {}, 3 x DisplayPort"
    add_card(maintainer, "PNY", "RTX 5080 Triple Fan 16GB OC", "VCG508016TFXPB1-O")
    add_card(maintainer, "PNY", "RTX 5080 ARGB EPIC-X RGB Triple Fan 16GB OC", "VCG508016TFXXPB1-O")

    assert is_matched(new_listing(title.format("RGB Lighting"), "graphics_card", ""))
    assert not is_matched(new_listing(title.format("ARGB EPIC-X RGB"), "graphics_card", ""))


def test_the_core_clock_is_not_a_core_version(maintainer):
    title = "ZOTAC GAMING GeForce RTX 5080 SOLID OC 16GB – {}"
    add_card(maintainer, "Zotac", "SOLID RTX 5080 16GB OC", "ZT-B50800J-10P")
    add_card(maintainer, "Zotac", "SOLID CORE RTX 5080 16GB OC", "ZT-B50800J2-10P")

    assert is_matched(new_listing(title.format("Core Clock 2640 MHz"), "graphics_card", ""))
    assert not is_matched(new_listing(title.format("CORE Edition"), "graphics_card", ""))


def add_power_supply(maintainer, manufacturer, name, part_number="ANY", watts="850"):
    maintainer.add_product(
        "power_supply",
        manufacturer=manufacturer,
        name=name,
        part_number=part_number,
        capacity_watts=watts,
    )


@pytest.mark.parametrize(
    ("manufacturer", "name", "title"),
    [
        (
            "Cooler Master",
            "Elite Gold 850W Gold Fully Modular ATX3.1",
            "Cooler Master Elite Gold 850 – 850W 80 PLUS Gold Fully Modular ATX 12V Ver. 3.1 PSU",
        ),
        (
            "Antec",
            "NeoECO NE850G M ATX3.0 850W Gold Fully Modular",
            "ANTEC 850W NeoECO NE850G M — ATX3.0, Full Modular PSU, 80 Plus Gold, PCIE 5.0",
        ),
        (
            "Antec",
            "NeoECO NE850G M ATX3.0 850W Gold Fully Modular White",
            "ANTEC 850W NeoECO NE850G M White — ATX3.0, Full Modular PSU, 80 Plus Gold",
        ),
        ("Corsair", "RM850x 850W Gold Fully Modular", "Corsair RM850x — 850 Watt 80 PLUS Gold"),
        (
            "darkFlash",
            "PMT850 850W Gold Fully Modular ATX3.0 White",
            "DarkFlash PMT850W White 850W 80 PLUS Gold Full Modular ATX 3.0 Power Supply",
        ),
        (
            "Gigabyte",
            "AORUS Elite P850W 850W Platinum Fully Modular ATX3.0",
            "AORUS ELITE P850W 80+ Platinum Full Modular PCIe 5.0 — ATX 3.0",
        ),
        (
            "MSI",
            "MAG A850BN PCIE5 850W Bronze Non-Modular",
            "MSI MAG A850BN PCIE5 850W Power Supply — 80 PLUS Bronze, Non-Modular, 16-pin (300W)",
        ),
    ],
)
def test_a_power_supply_is_matched_by_its_title(maintainer, manufacturer, name, title):
    add_power_supply(maintainer, manufacturer, name)

    assert is_matched(new_listing(title, "power_supply", ""))


@pytest.mark.parametrize(
    "title",
    [
        # Another wattage, efficiency rating, modularity, colour or version.
        "Corsair RM850x 750W 80 PLUS Gold Fully Modular",
        "Corsair RM750x 750 Watt 80 PLUS Gold Fully Modular",
        "Corsair RM850x 850W 80 PLUS Platinum Fully Modular",
        "Corsair RM850x 850W 80 PLUS Gold Semi-Modular",
        "Corsair RM850x 850W 80 PLUS Gold Non Modular",
        "Corsair RM850x White 850W 80 PLUS Gold",
        "Corsair RM850x SHIFT 850W 80 PLUS Gold",
        "Corsair RM850x 850W 80 PLUS Gold V2",
        "Corsair RMx RM850x 850W 80 PLUS Gold",
        "Corsair RM850x Cybenetics ATX Series 850W",
        # More than one power supply, or not a new one.
        "Corsair RM850x 850W + Cable Kit",
        "Used Corsair RM850x 850W 80 PLUS Gold",
        "Corsair RM850x 850W Gold Fully Modular WHT",
        "Corsair RM850x 850W Gold Fully Modular Snow",
        "Corsair RM850x 850W Gold Fully Modular LE",
        "DarkFlash RM850x 850W 80 PLUS Gold",
        # Another part number.
        "Corsair RM850x 850W 80 PLUS Gold CP-9020180-UK",
    ],
)
def test_another_power_supply_stays_in_the_queue(maintainer, title):
    add_power_supply(maintainer, "Corsair", "RM850x 850W Gold Fully Modular", "CP-9020200")

    assert not is_matched(new_listing(title, "power_supply", ""))


def test_a_power_supply_of_another_atx_version_stays_in_the_queue(maintainer):
    add_power_supply(maintainer, "Antec", "NE850G M ATX3.1 850W Gold Fully Modular")

    assert not is_matched(new_listing("Antec NE850G M ATX3.0 850W", "power_supply", ""))
    assert not is_matched(new_listing("Antec NE850G M 850W", "power_supply", ""))
    assert is_matched(new_listing("Antec NE850G M ATX 3.1 850W", "power_supply", ""))


def test_a_longer_name_of_the_same_power_supply_leaves_doubt(maintainer):
    add_power_supply(maintainer, "Antec", "GSK850 850W Gold Fully Modular", "GSK850")
    add_power_supply(maintainer, "Antec", "GSK850 V2 850W Gold Fully Modular", "GSK850 V2")

    assert not is_matched(new_listing("Antec GSK850 850W 80+ Gold", "power_supply", ""))
    assert is_matched(new_listing("Antec GSK850 V2 850W 80+ Gold", "power_supply", ""))


def test_a_part_number_in_the_title_tells_two_power_supplies_of_one_name_apart(maintainer):
    for part_number in ("CP-9020200", "CP-9020270"):
        add_power_supply(maintainer, "Corsair", "RM850x 850W Gold Fully Modular", part_number)

    assert not is_matched(new_listing("Corsair RM850x 850W", "power_supply", ""))
    assert is_matched(new_listing("Corsair RM850x 850W CP-9020270-UK", "power_supply", ""))


def test_the_retailers_part_number_does_not_excuse_another_wattage(maintainer):
    add_power_supply(maintainer, "Corsair", "RM850x 850W Gold Fully Modular", "SAME")

    assert not is_matched(new_listing("Corsair RM850x 750W", "power_supply", "SAME"))
    assert is_matched(new_listing("Corsair RM850x 850W", "power_supply", "SAME"))


def test_another_manufacturers_longer_name_leaves_no_doubt(maintainer):
    add_power_supply(maintainer, "Cooler Master", "Elite 850W Gold Fully Modular", "MPW-8501")
    add_power_supply(maintainer, "Gigabyte", "AORUS Elite 850W Platinum Fully Modular", "GP-AE850")

    assert is_matched(new_listing("Cooler Master Elite Gold 850W", "power_supply", ""))


def test_a_wattage_in_the_model_needs_no_w(maintainer):
    add_power_supply(
        maintainer,
        "Cooler Master",
        "MWE Bronze 850 V3 850W Bronze Non-Modular",
        "MPE-8501-ACAAW-3B",
    )
    title = "Cooler Master MWE Bronze 850 V3 — 80 Plus Bronze, Non Modular - MPE-8501-ACAAW-3B"

    assert is_matched(new_listing(title, "power_supply", ""))


@pytest.mark.parametrize("stated", ["80 PLUS Gold", "Semi-Modular"])
def test_what_a_power_supplys_name_does_not_record_leaves_doubt(maintainer, stated):
    add_power_supply(maintainer, "Gamdias", "AURA GP850 850W")

    assert not is_matched(new_listing(f"Gamdias AURA GP850 850W {stated}", "power_supply", ""))
    assert is_matched(new_listing("Gamdias AURA GP850 850W", "power_supply", ""))


@pytest.mark.parametrize(
    ("manufacturer", "name", "part_number", "title", "other_codes"),
    [
        (
            "Cooler Master",
            "MWE Gold V2 850W Gold Fully Modular",
            "MPE-8501-AFCAG",
            "Cooler Master MWE Gold 850 V2 850W Fully Modular",
            ["MPE-8501-AFCAG-3", "MPE-8501-AFCAG-3EU", "MPE-8501-AFCAG-3G"],
        ),
        (
            "Gigabyte",
            "UD850GM 850W Gold Fully Modular",
            "GP-UD850GM",
            "GIGABYTE UD850GM 850W 80 PLUS Gold Fully Modular",
            ["GP-UD850GM PG5", "GP-UD850GM-PG5", "GP-UD850GM PG5W", "PG5"],
        ),
    ],
)
def test_a_longer_part_number_is_another_power_supply(
    maintainer, manufacturer, name, part_number, title, other_codes
):
    add_power_supply(maintainer, manufacturer, name, part_number)

    for code in (part_number, f"{part_number}-EU"):
        assert is_matched(new_listing(f"{title} - {code}", "power_supply", ""))
    for code in other_codes:
        assert not is_matched(new_listing(f"{title} - {code}", "power_supply", ""))


def test_a_code_without_its_region_is_the_same_power_supply(maintainer):
    add_power_supply(
        maintainer, "Gigabyte", "AORUS Elite P850W 850W Platinum Fully Modular", "GP-AE850PM PG5"
    )
    title = "AORUS ELITE P850W 80+ Platinum Full Modular PCIe 5.0 — ATX 3.0 - GP-AE850PM PG5"

    assert is_matched(new_listing(title, "power_supply", ""))
    assert not is_matched(new_listing(f"{title} ICE", "power_supply", ""))


def test_an_atx_version_that_the_name_does_not_record_leaves_doubt(maintainer):
    add_power_supply(maintainer, "Corsair", "RM850x 850W Gold Fully Modular", "CP-9020200")

    assert not is_matched(new_listing("Corsair RM850x 850W ATX 3.1", "power_supply", ""))
    assert is_matched(new_listing("Corsair RM850x 850W", "power_supply", ""))
    # The part number says exactly which one it is.
    assert is_matched(new_listing("Corsair RM850x 850W ATX 3.1 CP-9020200-UK", "power_supply", ""))


def test_an_atx_version_at_the_end_of_the_name_need_not_be_in_the_title(maintainer):
    add_power_supply(
        maintainer, "Cooler Master", "Elite Gold 850W Gold Fully Modular ATX3.1", "MPX-8505-AFAG"
    )
    title = "Cooler Master Elite Gold 850W"

    assert is_matched(new_listing(title, "power_supply", ""))
    assert is_matched(new_listing(f"{title} ATX 12V Ver. 3.1", "power_supply", ""))
    assert not is_matched(new_listing(f"{title} ATX 3.0", "power_supply", ""))
    assert not is_matched(new_listing(f"{title} ATX 3.0 MPX-8505-AFAG", "power_supply", ""))


def add_cooler(maintainer, manufacturer, name, part_number="ANY", radiator=None):
    specs = {"cooler_type": "liquid", "radiator_mm": radiator}
    maintainer.add_product(
        "cooler",
        manufacturer=manufacturer,
        name=name,
        part_number=part_number,
        **(specs if radiator else {"cooler_type": "air"}),
    )


@pytest.mark.parametrize(
    ("manufacturer", "name", "part_number", "radiator", "title"),
    [
        (
            "Gigabyte",
            "AORUS WATERFORCE II 360 ICE",
            "ANY",
            "360",
            "AORUS WATERFORCE II 360 ICE Liquid CPU Cooler — 360mm Radiator with 3x120mm low noise"
            " ARGB Fans, compatible with Intel LGA1700 and AMD AM5 - WATERFORCE II 360 ICE",
        ),
        (
            "Arctic",
            "Liquid Freezer III 280 A-RGB White",
            "ACFRE00151A",
            "280",
            "Arctic Liquid Freezer III 280 A-RGB (White) AIO CPU Cooler - Intel 1851/1700 & AMD"
            " AM5/AM4 Compatible - 280mm Radiator - Dual P14 PWM A-RGB Fans",
        ),
        (
            "ASUS",
            "TUF Gaming LC II 360 ARGB",
            "90RC00M1-M0AAY0",
            "360",
            "Asus TUF Gaming LC II 360 ARGB Liquid Cooler With Aura Sync, 360MM Radiator, Black"
            " | 90RC00M1-M0UAY0",
        ),
        (
            "ASUS",
            "ROG Ryujin III 360 ARGB Extreme",
            "90RC0131-M0AAY0",
            "360",
            "ASUS ROG Ryujin III 360 ARGB Extreme – Asetek Gen8 V2 Pump, Thickened ARGB Fans",
        ),
        (
            "Cooler Master",
            "MasterLiquid 360 Core II White",
            "MLW-D36M-A18PA-RW",
            "360",
            "Cooler Master MasterLiquid 360 Core II AIO Liquid CPU Cooler White – 360mm Radiator,"
            " Triple 120mm PWM Fans, ARGB, Intel & AMD Support ( MLW-D36M-A18PA-RW)",
        ),
        (
            "Cooler Master",
            "MasterLiquid PL360 Flux",
            "MLY-D36M-A23PZ-R1",
            "360",
            "CoolerMaster MasterLiquid PL360 FLUX Close-Loop AIO CPU Liquid Cooler",
        ),
        (
            "Cooler Master",
            "Hyper 212 Spectrum V3",
            "RR-S4NA-17PA-R1",
            None,
            "Cooler Master Hyper 212 Spectrum V3 — ARGB Auto Detection, Nickel Plated Heat Pipes,"
            " Wide Range Compatibility - RR-S4NA-17PA-R1",
        ),
        (
            "Corsair",
            "iCUE H170i ELITE LCD XT",
            "ANY",
            "420",
            "Corsair iCUE H170i Elite LCD XT 420mm Liquid CPU Cooler - IPS LCD Screen - Black",
        ),
        (
            "Noctua",
            "NH-U9S",
            "ANY",
            None,
            "Noctua NH-U9S 92mm Single-Tower CPU Cooler with 5 Heatpipes — NF-A9 PWM Fan",
        ),
        ("Redragon", "CC-2313", "CC-2313", None, "Redragon CC2313 CPU Air Cooler – 250W TDP"),
        (
            "Thermalright",
            "Peerless Assassin 140 SE ARGB",
            "ANY",
            None,
            "Thermalright Peerless Assassin 140 SE ARGB Black Dual-Tower CPU Air Cooler –"
            " 6x 6mm Heatpipes, 120mm + 140mm PWM ARGB Fans",
        ),
        (
            "Thermalright",
            "Elite Vision 360 White ARGB",
            "ANY",
            "360",
            "Thermalright Elite Vision 360 White ARGB AIO Liquid CPU Cooler — Magnetic IPS LCD"
            " Display, S-FDB V2 Bearings",
        ),
    ],
)
def test_a_cooler_is_matched_by_its_title(
    maintainer, manufacturer, name, part_number, radiator, title
):
    add_cooler(maintainer, manufacturer, name, part_number, radiator)

    assert is_matched(new_listing(title, "cooler", ""))


@pytest.mark.parametrize(
    "title",
    [
        # Another radiator size, colour, lighting, display or version.
        "Cooler Master MasterLiquid Core II 240 Black AIO Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core II 360 Black Liquid CPU Cooler, 240mm Radiator",
        "Cooler Master MasterLiquid Core II 360 White AIO Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core II 360 Black / White AIO Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core II 360 / Black",
        "Cooler Master MasterLiquid Core II 360 AIO Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core II 360 Black ARGB AIO Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core II LCD 360 Black AIO Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core II Digital 360 Black Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core 360 Black AIO Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core II 360 Black V2 AIO Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core II 360 Black Liquid CPU Cooler – V2",
        "Cooler Master MasterLiquid Core II Performance 360 Black AIO Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core II 360 Black Liquid CPU Cooler – Grey",
        "Cooler Master MasterLiquid Core II 360 Black Liquid CPU Cooler – 240 Radiator",
        # Not a new cooler, or not only that.
        "Used Cooler Master MasterLiquid Core II 360 Black Liquid CPU Cooler",
        "Cooler Master MasterLiquid Core II 360 Black Liquid CPU Cooler – Used",
        "Cooler Master MasterLiquid Core II 360 Black Liquid CPU Cooler + Ryzen 5 7600",
        "Cooler Master MasterLiquid Core II 360 Black Replacement Fan",
        "Thermal Paste for Cooler Master MasterLiquid Core II 360 Black",
        "Cooler Master MasterLiquid Core II 360 Black Air Cooler",
        # Another manufacturer or part number.
        "Corsair MasterLiquid Core II 360 Black AIO Liquid CPU Cooler",
        "MasterLiquid Core II 360 Black AIO Liquid CPU Cooler – Corsair",
        "Cooler Master MasterLiquid Core II 360 Black Liquid CPU Cooler MLW-D36M-A18PA-R2",
    ],
)
def test_another_cooler_stays_in_the_queue(maintainer, title):
    name = "MasterLiquid Core II 360 Black"
    add_cooler(maintainer, "Cooler Master", name, "MLW-D36M-A18PA-R1", "360")

    assert is_matched(new_listing(f"Cooler Master {name} Liquid CPU Cooler", "cooler", ""))
    assert not is_matched(new_listing(title, "cooler", ""))


def test_a_part_number_of_the_cooler_with_a_display_leaves_doubt(maintainer):
    add_cooler(maintainer, "ASUS", "ROG Strix LC III 360 ARGB", "90RC00T1-M0AAY0", "360")
    add_cooler(maintainer, "ASUS", "ROG Strix LC III 360 ARGB LCD", "90RC00W1-M0AAY0", "360")
    title = "ASUS ROG Strix LC III 360 aRGB CPU Liquid Cooling, 360mm Radiator, Black | {}"

    assert not is_matched(new_listing(title.format("90RC00W1-M0UAY0"), "cooler", ""))
    assert is_matched(new_listing(title.format("90RC00T1-M0UAY0"), "cooler", ""))


def test_a_part_number_that_the_coolers_product_lacks_leaves_doubt(maintainer):
    add_cooler(maintainer, "ASUS", "ProArt LC 360", "ProArt LC 360", "360")

    assert is_matched(new_listing("ASUS ProArt LC 360 CPU liquid cooler", "cooler", ""))
    title = "ASUS ProArt LC 360 CPU liquid cooler | 90RC00N0-M0UAY0"
    assert not is_matched(new_listing(title, "cooler", ""))


def test_a_longer_name_of_the_same_cooler_leaves_doubt(maintainer):
    for name in ("Peerless Assassin 120 SE", "Peerless Assassin 120 SE ARGB"):
        add_cooler(maintainer, "Thermalright", name, name)
    title = "Thermalright Peerless Assassin 120 SE {}"

    assert is_matched(new_listing(title.format("CPU Cooler"), "cooler", ""))
    assert is_matched(new_listing(title.format("ARGB CPU Cooler"), "cooler", ""))
    assert not is_matched(new_listing(title.format("CPU Cooler — ARGB Fans"), "cooler", ""))


def test_a_black_cooler_that_has_no_lighting_leaves_doubt(maintainer):
    for name in ("Phantom Spirit 120 SE ARGB", "Phantom Spirit 120 SE Black"):
        add_cooler(maintainer, "Thermalright", name, name)
    title = "Thermalright Phantom Spirit 120 SE ARGB Dual-Tower CPU Cooler — ARGB 3-Pin 5V{}"

    assert not is_matched(new_listing(title.format(", Black"), "cooler", ""))
    assert is_matched(new_listing(title.format(""), "cooler", ""))


@pytest.mark.parametrize(
    ("manufacturer", "name", "other", "title", "feature"),
    [
        (
            "Arctic",
            "Liquid Freezer III 280",
            "Liquid Freezer III 280 A-RGB White",
            "ARCTIC Liquid Freezer III 280{} CPU Cooler",
            " (A-RGB)",
        ),
        (
            "ASUS",
            "Prime LC 360 ARGB White",
            "Prime LC 360 ARGB LCD",
            "ASUS Prime LC 360 ARGB White CPU Cooler{}",
            " - 2.3-inch LCD",
        ),
        (
            "Cooler Master",
            "Hyper 212 Black",
            "Hyper 212 3DHP Black ARGB",
            "Cooler Master Hyper 212 Black CPU Cooler{}",
            " - ARGB Fan",
        ),
    ],
)
def test_a_feature_of_another_version_in_the_description_leaves_doubt(
    maintainer, manufacturer, name, other, title, feature
):
    for cooler in (name, other):
        add_cooler(maintainer, manufacturer, cooler, cooler)

    assert not is_matched(new_listing(title.format(feature), "cooler", ""))
    assert is_matched(new_listing(title.format(""), "cooler", ""))


def test_a_cooler_with_a_blank_type_and_radiator_is_matched(maintainer):
    maintainer.add_product(
        "cooler", manufacturer="Cougar", name="Poseidon LT 360", part_number="Poseidon LT 360"
    )
    title = "Cougar POSEIDON LT 360 High-performance Cpu Liquid Cooler, {}mm Radiator"

    assert not is_matched(new_listing(title.format(240), "cooler", ""))
    assert is_matched(new_listing(title.format(360), "cooler", ""))


def test_a_cooler_in_black_is_not_the_one_without_a_colour(maintainer):
    for name in ("Peerless Assassin 120 SE", "Peerless Assassin 120 SE Black"):
        add_cooler(maintainer, "Thermalright", name, name)
    listing = new_listing("Thermalright Peerless Assassin 120 SE Black CPU Cooler", "cooler", "")

    assert is_matched(listing)
    listing.refresh_from_db()
    assert listing.product.name == "Peerless Assassin 120 SE Black"


def test_the_retailers_part_number_does_not_excuse_another_radiator(maintainer):
    add_cooler(maintainer, "MSI", "MAG CORELIQUID A13 360", "SAME", "360")

    assert not is_matched(new_listing("MSI MAG CORELIQUID A13 240", "cooler", "SAME"))
    assert is_matched(new_listing("MSI MAG CORELIQUID A13 360", "cooler", "SAME"))


def add_case(maintainer, manufacturer, name, part_number="CODE", **specs):
    return maintainer.add_product(
        "case", manufacturer=manufacturer, name=name, part_number=part_number, **specs
    )


@pytest.mark.parametrize(
    ("manufacturer", "name", "title"),
    [
        (
            "ASUS",
            "Prime AP303 TG Black",
            "ASUS Prime AP303 TG Black ATX Mid-Tower Case – 44L Compact Chassis, Tempered Glass "
            "Side Panel, Supports up to 360 mm GPU and 360 mm Radiator, USB 3.2 Gen 2x2 Type-C",
        ),
        (
            "Cooler Master",
            "Elite 690 Wood ARGB White",
            "Cooler Master Elite 690 Wood ARGB ATX Mid-Tower Case – White, 3x ARGB Fans Inc. - "
            "Natural Wood Front Panel, 270° Panoramic Tempered Glass, USB-C 20Gbps",
        ),
        (
            "HYTE",
            "Y70 Touch Infinite Pitch Black",
            "HYTE Y70 Touch Infinite ATX Dual-Chamber Pitch Black Case, 14.9 Inch Integrated 2.5K "
            "IPS Multi-Touch LCD — Panoramic Tempered Glass, 4-Slot Vertical GPU Mount",
        ),
        (
            "darkFlash",
            "DRX90 Glass White",
            "DarkFlash DRX90 Glass White ATX Mid-Tower PC Case + 4 ARGB Fans – Magnetic "
            "Interchangeable Front Panel (Glass/Mesh), 7 PCIe Slots, USB Type-C",
        ),
        (
            "Jonsbo",
            "D33 Wood White",
            "JONSBO D33 WOOD White Micro-ATX PC Case, Wood-Grain Front, Supports Mini-ITX/M-ATX, "
            "ATX/SFX PSU, 360mm Top Radiator, 435mm GPU, 172mm CPU Cooler",
        ),
        (
            "Antec",
            "C6 Wood",
            "Antec C6 Wood Mid Tower PC Case, Walnut Wood Accents, Tempered Glass, Side-Mounted "
            "PSU Chamber, Back-Connect Support",
        ),
        (
            "ASUS",
            "ProArt PA401 Wood Edition TG",
            "ASUS ProArt PA401 Wood Edition Tempered Glass Panel ATX Mid-Tower Case — "
            "FSC-Certified Ash Wood Front, Tempered Glass Side Panel, Dual 160mm Front Fans",
        ),
        (
            "HYTE",
            "X50 Air Snow White",
            "HYTE X50 Air Snow White ATX Mid-Tower Case – 63 L, Full-Coverage Micro-Mesh",
        ),
    ],
)
def test_a_title_that_names_exactly_one_case_is_matched(maintainer, manufacturer, name, title):
    add_case(maintainer, manufacturer, name)

    assert is_matched(new_listing(title, "case", ""))


@pytest.mark.parametrize(
    "title",
    [
        # Another colour, or none.
        "ASUS Prime AP303 Mesh White ATX Mid-Tower Case",
        "ASUS Prime AP303 Mesh ATX Mid-Tower Case",
        "ASUS Prime AP303 Mesh ATX Mid-Tower Case – White, USB-C",
        "ASUS Prime AP303 Mesh Black ATX Mid-Tower Case – 44L, White Interior",
        # Another panel.
        "ASUS Prime AP303 TG Black ATX Mid-Tower Case",
        "ASUS Prime AP303 Tempered Glass Black ATX Mid-Tower Case",
        "ASUS Prime AP303 Black ATX Mid-Tower Case",
        "ASUS Prime AP303 Mesh Black ATX Mid-Tower Case – Tempered Glass Front",
        # Another model.
        "ASUS Prime AP303 Mesh Plus Black ATX Mid-Tower Case",
        "ASUS Prime AP303 Mesh Compact Black ATX Case",
        "ASUS Prime AP303 Mesh ARGB Black ATX Mid-Tower Case",
        "ASUS Prime AP202 Mesh Black ATX Mid-Tower Case",
        "Antec Prime AP303 Mesh Black ATX Mid-Tower Case",
        # More than a case, or only something for it.
        "ASUS Prime AP303 Mesh Black ATX Case – Includes 4 Fans & 650W PSU",
        "ASUS Prime AP303 Mesh Black ATX Case – Includes 4 Fans & Atom V650 PSU",
        "ASUS Prime AP303 Mesh Black ATX Case – Includes Power Supply",
        "ASUS Prime AP303 Mesh Black ATX Case + Prime Power Supply",
        "ASUS Prime AP303 Mesh Black ATX Case Bundle – 6x ARGB Fans",
        "Fan for ASUS Prime AP303 Mesh Black ATX Case",
        "ASUS Prime AP303 Mesh Black ATX Case – Used",
    ],
)
def test_another_case_stays_in_the_queue(maintainer, title):
    add_case(maintainer, "ASUS", "Prime AP303 Mesh Black")

    assert not is_matched(new_listing(title, "case", ""))


def test_a_mesh_case_described_with_the_glass_of_another_stays_in_the_queue(maintainer):
    add_case(maintainer, "HYTE", "X50 Air Pitch Black")
    title = "HYTE X50A Pitch Black ATX Mid-Tower Case – 63 L Volume"

    assert is_matched(new_listing(title, "case", ""))
    assert not is_matched(
        new_listing(f"{title}, Laminated Acoustic Glass, Up to 430mm GPU Support", "case", "")
    )


def test_the_retailers_part_number_does_not_excuse_another_colour_of_a_case(maintainer):
    add_case(maintainer, "NZXT", "H6 Flow RGB Black", "CC-H61FB-R1")

    assert not is_matched(new_listing("NZXT H6 Flow RGB White Case", "case", "CC-H61FB-R1"))
    assert is_matched(new_listing("NZXT H6 Flow RGB Black Case", "case", "CC-H61FB-R1"))


@pytest.mark.parametrize(
    ("manufacturer", "name", "title"),
    [
        (
            "Cougar",
            "Archon 2 Mesh RGB White",
            "Cougar Archon 2 Mesh RGB Mid Tower Case White — Tempered Glass Side Panel, "
            "3x 120mm ARGB Fans Pre-installed, USB 3.0 x 2 + USB 2.0 x 1, 7 Expansion Slots",
        ),
        (
            "Jonsbo",
            "TK-4 Wood Black",
            "JONSBO TK-4 Wood Black PC Case, SGCC Steel + 4mm Glass + Aluminum + Wood Accent, "
            "Supports ITX/M-ATX/ATX, 360mm/420mm Radiators",
        ),
        (
            "Lian Li",
            "V3000 Plus White GGF Edition",
            "Lian Li V3000 PLUS White GGF Edition Full Tower Case — Aluminum & Tempered Glass, "
            "Up to 3x 480mm Radiators + 1x 360mm, 16 Fans",
        ),
    ],
)
def test_a_plus_between_details_of_a_case_adds_nothing(maintainer, manufacturer, name, title):
    add_case(maintainer, manufacturer, name)

    assert is_matched(new_listing(title, "case", ""))


@pytest.mark.parametrize("extra", ["1x 360mm AIO", "360mm Radiator", "RTX 5070", "USB Hub"])
def test_a_case_sold_with_something_else_stays_in_the_queue(maintainer, extra):
    add_case(maintainer, "Cougar", "Archon 2 Mesh RGB White")

    assert not is_matched(new_listing(f"Cougar Archon 2 Mesh RGB White + {extra}", "case", ""))


def test_a_plus_at_the_end_of_a_word_is_another_case(maintainer):
    add_case(maintainer, "NZXT", "H9 Flow RGB White", "CM-H92FW-R1")
    add_case(maintainer, "NZXT", "H9 Flow RGB+ White", "CM-H92FW-P1")

    for name, part_number in (("RGB", "CM-H92FW-R1"), ("RGB+", "CM-H92FW-P1")):
        listing = new_listing(f"NZXT H9 Flow {name} White Large Dual-Chamber Case", "case", "")
        assert is_matched(listing)
        assert listing.product.part_number == part_number


@pytest.mark.parametrize(
    "rest",
    [
        # Sold with more than fans.
        "Includes ATX Power Supply",
        "Includes ATX PSU & 4 Fans",
        "Includes 360mm AIO Cooler",
        "With 360mm AIO Liquid Cooler",
        "Includes RTX 5070",
        # Another front.
        "Front Tempered Glass Panel",
        "Tempered Glass Front Panel",
        # The part number of the white one.
        "90DC00V3-B38000",
    ],
)
def test_the_rest_of_a_title_can_mean_another_case_or_more(maintainer, rest):
    add_case(maintainer, "ASUS", "Prime AP303 Mesh Black", "90DC00V0-B38000")
    title = "ASUS Prime AP303 Mesh Black ATX Mid-Tower Case"

    assert not is_matched(new_listing(f"{title} – {rest}", "case", ""))
    assert is_matched(new_listing(f"{title} – Includes 3x Fans, 90DC00V0-B38000", "case", ""))


@pytest.mark.parametrize(
    "title",
    [
        "HYTE Y60 Pitch Black, PCIe 4.0 Riser Cable",
        "HYTE Y60 Pitch Black Panel",
        "HYTE Y60 Pitch Black Case – Replacement Tempered Glass Side Panel",
    ],
)
def test_a_part_for_a_case_stays_in_the_queue(maintainer, title):
    add_case(maintainer, "HYTE", "Y60 Pitch Black")

    assert not is_matched(new_listing(title, "case", ""))


@pytest.mark.parametrize(
    ("manufacturer", "name", "other", "rest"),
    [
        ("NZXT", "H6 Flow Black", "H6 Flow RGB Black", "Tempered Glass & 3x F120 RGB Fans"),
        ("Cougar", "Archon 2 RGB Black", "Archon 2 Mesh RGB Black", "Mesh Front Panel"),
        ("darkFlash", "DK431 Black", "DK431 Glass Black", "Tempered Glass Front Panel"),
        ("Cooler Master", "Elite 502 Black", "Elite 502 Lite Black", "Lite Version"),
        ("HYTE", "Y70 Pitch Black", "Y70 Touch Infinite Pitch Black", "Touch Infinite LCD"),
        ("HYTE", "X50 Pitch Black", "X50 Air Pitch Black", "Full-Coverage Micro-Mesh"),
    ],
)
def test_a_case_described_as_another_version_stays_in_the_queue(
    maintainer, manufacturer, name, other, rest
):
    add_case(maintainer, manufacturer, name, "ONE")
    add_case(maintainer, manufacturer, other, "OTHER")

    assert not is_matched(new_listing(f"{manufacturer} {name} ATX Case – {rest}", "case", ""))
    assert is_matched(new_listing(f"{manufacturer} {name} ATX Case – USB-C", "case", ""))


def test_a_case_for_another_size_of_motherboard_stays_in_the_queue(maintainer):
    add_case(maintainer, "darkFlash", "L285 Black", "L285 Black", largest_motherboard="ATX")
    add_case(maintainer, "darkFlash", "L285M Black", largest_motherboard="Micro-ATX")

    assert not is_matched(new_listing("DarkFlash L285 M-ATX PC Case (Black)", "case", ""))
    assert is_matched(new_listing("DarkFlash L285 ATX PC Case (Black)", "case", ""))
    assert not is_matched(new_listing("DarkFlash L285M ATX PC Case (Black)", "case", ""))
    assert is_matched(new_listing("DarkFlash L285M M-ATX PC Case (Black)", "case", ""))


@pytest.mark.parametrize(
    ("manufacturer", "name", "title"),
    [
        (
            "Cooler Master",
            "MasterBox TD500 Mesh V2 Black",
            "Cooler Master MasterBox TD500 Mesh V2 - E-ATX Mid-Tower PC Case with Tessellated "
            "Mesh, 3 x 120mm Pre-Installed ARGB Fans, Tempered Glass Side Panel, Type-C - Black",
        ),
        (
            "Corsair",
            "iCUE 7000X RGB TG Black",
            "Corsair iCUE 7000X RGB Tempered Glass Full-Tower ATX PC Case — Black - CC-9011226-WW",
        ),
        (
            "Corsair",
            "iCUE 220T RGB TG Black",
            "Corsair iCUE 220T RGB Tempered Glass Mid-Tower Smart Case — Black",
        ),
        (
            "XPG",
            "Battlecruiser II White",
            "XPG Battlecruiser II Mid-Tower ATX PC Gaming Case — Exoskeleton-Driven, 420mm "
            "Radiator Support, GPU Holder, Cable Management - White",
        ),
        (
            "Lian Li",
            "SUP01 Black",
            "Lian-Li SUP01 Small Tower ATX Case Black — Stand Up Platform Design, PCIe 4.0 Riser "
            "Cables, 3 Side Mesh Panels",
        ),
    ],
)
def test_a_colour_can_come_at_the_end_or_before_the_part_number(
    maintainer, manufacturer, name, title
):
    add_case(maintainer, manufacturer, name, "CC-9011226-WW")

    assert is_matched(new_listing(title, "case", ""))


@pytest.mark.parametrize(
    "title",
    [
        "Corsair iCUE 7000X RGB Tempered Glass Full-Tower ATX PC Case — White - CC-9011227-WW",
        "Corsair iCUE 7000X RGB Tempered Glass Full-Tower ATX PC Case — Black - CC-9011227-WW",
        "Corsair iCUE 7000X RGB Tempered Glass Full-Tower ATX PC Case — Black Fans - White",
        "Corsair iCUE 7000X RGB Tempered Glass Full-Tower ATX PC Case — White Interior - Black",
    ],
)
def test_a_colour_at_the_end_can_contradict_the_case(maintainer, title):
    add_case(maintainer, "Corsair", "iCUE 7000X RGB TG Black", "CC-9011226-WW")

    assert not is_matched(new_listing(title, "case", ""))


def test_birch_wood_suggests_the_white_antec(maintainer):
    add_case(maintainer, "Antec", "FLUX", "FLUX")
    add_case(maintainer, "Antec", "FLUX White", "FLUX White")
    rest = "— 5 x PWM Fans Included, Front Panel With Birch Wood, Mid-Tower E-ATX PC Case"

    assert not is_matched(new_listing(f"Antec FLUX {rest}", "case", ""))
    assert is_matched(new_listing(f"Antec FLUX White {rest}", "case", ""))
