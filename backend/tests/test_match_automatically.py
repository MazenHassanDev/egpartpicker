"""A Listing that clearly sells one Product is matched without the maintainer."""

import pytest
from django.core.management import call_command

from catalog.management.commands.add_products import FILES
from catalog.matching import match_automatically
from catalog.models import Listing, Retailer

from .el_badr_site import ASUS_B850M, MSI_H610M, by_address
from .public_api import offers
from .test_suggest_matches import suggested
from .test_upload_pages import MOTHERBOARDS, saved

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

    maintainer.upload(saved("motherboard-1"), category=MOTHERBOARDS)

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


def new_listing(title, category, part_number="SAME"):
    return Listing.objects.create(
        retailer=Retailer.objects.get(slug="el-badr"),
        url=f"https://example.com/{Listing.objects.count()}",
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


@pytest.mark.parametrize("part_number", ["", " ", "DIFFERENT"])
def test_the_name_alone_is_not_enough(maintainer, part_number):
    maintainer.add_product("cpu", name="Ryzen 5 7600", part_number="SAME")

    assert not is_matched(new_listing("AMD Ryzen 5 7600", "cpu", part_number))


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
