"""The review queue suggests likely Products, and only the maintainer turns one into a Match."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from catalog.models import Listing

from .el_badr_site import ASUS_B850M, MSI_H610M, RYZEN_3600, by_address
from .public_api import offers

pytestmark = pytest.mark.django_db


@pytest.fixture
def crawled(el_badr, maintainer):
    """Listings by address, after one crawl."""
    el_badr.crawl()
    return by_address(maintainer.listings())


@pytest.fixture
def listing_titled(crawled):
    """Gives a crawled Listing another title, as another Retailer might word it."""

    def retitle(title, category, part_number=""):
        listing = crawled[RYZEN_3600]
        Listing.objects.filter(pk=listing.pk).update(
            title=title, category=category, part_number=part_number
        )
        return listing

    return retitle


def test_likely_products_are_suggested_best_first(crawled, maintainer):
    for name, number in [
        ("PRIME X870-P WIFI", "UNLIKELY"),
        ("TUF GAMING B850-PLUS WIFI", "LARGER"),
        ("TUF GAMING B850M-PLUS WIFI7 W", "WHITE"),
        ("TUF GAMING B850M-PLUS WIFI7", "BLACK"),
    ]:
        maintainer.add_product("motherboard", manufacturer="ASUS", name=name, part_number=number)

    assert maintainer.suggestions(crawled[ASUS_B850M]) == ["WHITE", "BLACK", "LARGER"]
    assert maintainer.suggestions_in_queue(crawled[ASUS_B850M]) == ["WHITE", "BLACK", "LARGER"]


def test_nothing_is_suggested_without_a_likely_product(crawled, maintainer):
    maintainer.add_product("motherboard", manufacturer="MSI", name="MAG X870 TOMAHAWK")
    maintainer.add_product("cpu", name="Ryzen 5 9600X")

    assert maintainer.suggestions(crawled[MSI_H610M]) == []
    assert maintainer.suggestions(crawled[RYZEN_3600]) == []


def test_an_identical_part_number_ranks_first(crawled, maintainer):
    maintainer.add_product(
        "motherboard", manufacturer="MSI", name="PRO H610M-S DDR4", part_number="SAME-NAME"
    )
    # Nothing in this name is in the Listing's title.
    maintainer.add_product(
        "motherboard", manufacturer="Micro-Star", name="Board", part_number="911-7e44-013"
    )

    assert maintainer.suggestions(crawled[MSI_H610M]) == ["911-7e44-013", "SAME-NAME"]


def test_a_missing_part_number_is_not_identical_to_anything(listing_titled, maintainer):
    maintainer.add_product("cpu", name="Ryzen 5 9600X")

    assert maintainer.suggestions(listing_titled("Something else", "cpu")) == []


def test_only_products_of_the_same_category_are_suggested(listing_titled, maintainer):
    maintainer.add_product("motherboard", part_number="SAME")

    listing = listing_titled("MSI PRO B650M-A WIFI", "cpu", part_number="SAME")

    assert maintainer.suggestions(listing) == []


@pytest.mark.parametrize(
    ("category", "title", "expected"),
    [
        ("graphics_card", "Gigabyte RTX 5070 WINDFORCE OC 12GB", ["OC", "PLAIN"]),
        ("graphics_card", "Gigabyte RTX5070 Windforce 12 GB", ["PLAIN", "OC"]),
        ("cpu", "AMD Ryzen 5 7600X, AM5", ["7600X", "7600"]),
        # The "x16" says nothing about which CPU it is.
        ("cpu", "AMD Ryzen 5 7600 Tray, PCIe 5.0 x16", ["7600", "7600X"]),
        ("memory", "Kingston Fury Beast 32 GB DDR5", ["32GB", "16GB"]),
    ],
)
def test_near_identical_models_are_all_suggested(
    listing_titled, maintainer, category, title, expected
):
    for card, number in [("RTX 5070 WINDFORCE OC", "OC"), ("RTX 5070 WINDFORCE", "PLAIN")]:
        maintainer.add_product("graphics_card", name=card, part_number=number)
    for cpu in ["7600", "7600X"]:
        maintainer.add_product("cpu", name=f"Ryzen 5 {cpu}", part_number=cpu)
    for size in ["16GB", "32GB"]:
        maintainer.add_product("memory", name=f"FURY Beast {size}", part_number=size)

    assert maintainer.suggestions(listing_titled(title, category)) == expected


def test_the_list_is_short_but_never_splits_equally_likely_products(listing_titled, maintainer):
    listing = listing_titled("Lian Li LANCOOL 216 RGB Case", "case")
    for number in range(4):
        maintainer.add_product("case", name="LANCOOL 216 RGB", part_number=f"BEST-{number}")
    # Only the colour differs, which the title does not give.
    for number in range(3):
        maintainer.add_product("case", name="LANCOOL 216", part_number=f"EQUAL-{number}")
    maintainer.add_product("case", name="LANCOOL 216 Mesh Performance", part_number="LAST")

    assert maintainer.suggestions(listing) == [
        *(f"BEST-{number}" for number in range(4)),
        *(f"EQUAL-{number}" for number in range(3)),
    ]


def test_every_other_product_can_still_be_matched(crawled, maintainer):
    maintainer.add_product("motherboard", manufacturer="ASUS", name="Other", part_number="OTHER")
    maintainer.add_product("motherboard", part_number="911-7E44-013")

    first, second = maintainer.products_to_match(crawled[MSI_H610M])

    assert "911-7E44-013" in first
    assert "OTHER" in second


def test_a_suggestion_is_not_a_match(crawled, el_badr, maintainer, client):
    maintainer.add_product("motherboard", manufacturer="MSI", part_number="911-7E44-013")
    listing = crawled[MSI_H610M]
    assert maintainer.suggestions(listing) == ["911-7E44-013"]

    maintainer.review(listing)  # Saved without choosing anything.
    el_badr.crawl()

    assert offers(client) == {"911-7E44-013": []}
    assert MSI_H610M in by_address(maintainer.review_queue())
    assert maintainer.decisions(listing) == []


def suggested(decision):
    return [suggestion["part_number"] for suggestion in decision.suggestions]


def test_each_decision_records_what_was_suggested(crawled, maintainer):
    board = {"manufacturer": "MSI", "name": "PRO H610M-S DDR4"}
    listing = crawled[MSI_H610M]
    maintainer.ignore_together([listing])
    maintainer.add_product("motherboard", **board, part_number="SIMILAR")
    maintainer.review(listing, product="SIMILAR")
    maintainer.add_product("motherboard", **board, part_number="911-7E44-013")
    maintainer.review(listing)
    maintainer.ignore_together([listing])

    decisions = maintainer.decisions(listing)

    assert [(decision.decision, suggested(decision)) for decision in decisions] == [
        ("ignored", ["911-7E44-013", "SIMILAR"]),
        ("returned", ["911-7E44-013", "SIMILAR"]),
        ("matched", ["SIMILAR"]),
        ("ignored", []),
    ]
    # Enough to tell whether the Match was suggested, and in which place.
    assert decisions[2].suggestions[0]["product"] == decisions[2].product_id


def test_a_product_created_from_a_listing_was_not_suggested(crawled, maintainer):
    maintainer.add_product("motherboard", manufacturer="MSI", name="PRO H610M-S", part_number="OLD")

    maintainer.add_product_from(crawled[MSI_H610M], manufacturer="MSI")

    [decision] = maintainer.decisions(crawled[MSI_H610M])
    assert decision.product.part_number == "911-7E44-013"
    assert suggested(decision) == ["OLD"]
    # Not a wrong Suggestion: the right Product did not exist yet.
    assert decision.product_is_new


def test_a_match_with_a_product_that_existed_is_told_apart(crawled, maintainer):
    maintainer.add_product("motherboard", part_number="OLD")

    maintainer.review(crawled[MSI_H610M], product="OLD")

    [decision] = maintainer.decisions(crawled[MSI_H610M])
    assert not decision.product_is_new


def test_the_record_outlives_a_deleted_product(crawled, maintainer):
    maintainer.add_product("motherboard", manufacturer="MSI", part_number="911-7E44-013")
    maintainer.review(crawled[MSI_H610M], product="911-7E44-013")
    product_id = maintainer.decisions(crawled[MSI_H610M])[0].product_id
    maintainer.review(crawled[MSI_H610M])
    maintainer.browser.post(f"/admin/catalog/motherboard/{product_id}/delete/", {"post": "yes"})

    returned, matched = maintainer.decisions(crawled[MSI_H610M])

    assert matched.product is None
    assert suggested(matched) == suggested(returned) == ["911-7E44-013"]


def test_the_queue_loads_products_once(crawled, maintainer, django_assert_num_queries):
    """However many Listings it shows."""
    maintainer.add_product("motherboard")
    maintainer.add_product("cpu")
    with CaptureQueriesContext(connection) as for_one:
        assert len(maintainer.review_queue(q="H610M-S")) == 1

    with django_assert_num_queries(len(for_one)):
        assert len(maintainer.review_queue(q="A")) == len(crawled)


@pytest.mark.parametrize(
    ("category", "manufacturer", "title", "names"),
    [
        # A short title leaves out much of a full name.
        (
            "memory",
            "Kingston",
            "Kingston Fury Beast 32GB DDR5 Memory",
            ["FURY Beast 32GB (2x16GB) DDR5-6000 CL30 Black"],
        ),
        ("case", "NZXT", "NZXT H5 Flow", ["H5 Flow (2024)", "H7 Flow"]),
        # Spaces differ.
        ("cooler", "DeepCool", "DeepCool AK 400 CPU Air Cooler", ["AK400"]),
        ("cooler", "DeepCool", "DeepCool AK400 CPU Air Cooler", ["AK 400"]),
        ("power_supply", "Corsair", "Corsair RM 850x 80 Plus Gold", ["RM850x"]),
        ("cpu", "AMD", "AMD Ryzen 7 5800X 3D Processor", ["Ryzen 7 5800X3D", "Ryzen 7 5800X"]),
        (
            "memory",
            "Corsair",
            "Corsair Vengeance 32GB (2x16GB) DDR5 6000MHz CL30",
            [
                "Vengeance 32GB (2 x 16GB) DDR5 6000 CL30",
                "Vengeance RGB 32GB (2 x 16GB) DDR5 6000 CL30",
                "Vengeance 32GB (2 x 16GB) DDR5 6000 CL36",
            ],
        ),
    ],
)
def test_retailers_word_names_differently(
    listing_titled, maintainer, category, manufacturer, title, names
):
    for number, name in reversed(list(enumerate(names))):
        maintainer.add_product(
            category, manufacturer=manufacturer, name=name, part_number=str(number)
        )

    shown = maintainer.suggestions(listing_titled(title, category))

    # The first is the right one. The order of the others does not matter.
    assert shown[0] == "0"
    assert sorted(shown) == [str(number) for number in range(len(names))]


def test_a_version_of_a_suggested_product_is_never_cut_off(listing_titled, maintainer):
    for model in ["AERO", "AORUS", "EAGLE", "GAMING", "WINDFORCE"]:
        maintainer.add_product("graphics_card", name=f"RTX 5070 {model} OC", part_number=model)
    maintainer.add_product("graphics_card", name="RTX 5070 EAGLE", part_number="PLAIN")
    maintainer.add_product("graphics_card", name="RTX 5070 MASTER ICE", part_number="OTHER")

    shown = maintainer.suggestions(listing_titled("Gigabyte RTX 5070 OC 12GB", "graphics_card"))

    assert shown == ["AERO", "AORUS", "EAGLE", "GAMING", "WINDFORCE", "PLAIN"]
