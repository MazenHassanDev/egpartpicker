"""Visitors put together a Build and are told whether its Products work together."""

import pytest

from compatibility import Limits

pytestmark = pytest.mark.django_db


@pytest.fixture
def catalog(maintainer, client):
    """Adds Products by name through the admin and returns their ids."""

    def add(category, name, **fields):
        maintainer.add_product(category, name=name, part_number=name, **fields)
        products = client.get(f"/api/products?category={category}").json()
        return next(product["id"] for product in products if product["name"] == name)

    return add


@pytest.fixture
def ryzen_7600(maintainer, catalog):
    maintainer.add_cpu_generation("Ryzen 7000")
    return catalog("cpu", "Ryzen 5 7600", socket="AM5", generation="Ryzen 7000")


def test_a_build_is_judged_with_reasons(client, catalog, ryzen_7600):
    board = catalog(
        "motherboard",
        "PRO B650M-A WIFI",
        socket="AM5",
        bios_support=[("Ryzen 7000", "Needs a newer BIOS version", "7D77v1D")],
    )

    build = client.get(f"/api/build?cpu={ryzen_7600}&motherboard={board}").json()

    assert build["parts"]["cpu"]["name"] == "Ryzen 5 7600"
    assert build["parts"]["motherboard"]["name"] == "PRO B650M-A WIFI"
    assert build["compatibility"] == {
        "outcome": "warning",
        "verdicts": [
            {
                "rule": "cpu_socket",
                "outcome": "compatible",
                "reason": "socket_match",
                "values": {"cpu_socket": "AM5", "motherboard_socket": "AM5"},
            },
            {
                "rule": "bios_support",
                "outcome": "warning",
                "reason": "bios_version_needed",
                "values": {"minimum_version": "7D77v1D"},
            },
        ],
    }


def test_an_incomplete_build_has_no_outcome(client, ryzen_7600):
    empty = client.get("/api/build").json()
    only_cpu = client.get(f"/api/build?cpu={ryzen_7600}").json()

    assert empty["parts"] == {
        "cpu": None,
        "motherboard": None,
        "memory": None,
        "graphics_card": None,
        "storage": [],
        "power_supply": None,
        "case": None,
        "cooler": None,
    }
    assert empty["compatibility"] is None
    assert only_cpu["parts"]["cpu"]["id"] == ryzen_7600
    assert only_cpu["compatibility"] is None


def test_specs_left_blank_in_the_admin_make_a_build_unknown(client, catalog):
    cpu = catalog("cpu", "Ryzen 5 7600")
    board = catalog("motherboard", "PRO B650M-A WIFI")

    build = client.get(f"/api/build?cpu={cpu}&motherboard={board}").json()

    assert build["compatibility"]["outcome"] == "unknown"


@pytest.mark.parametrize("missing", [0, 999])
def test_a_product_that_no_longer_exists_leaves_the_rest_of_the_build(client, ryzen_7600, missing):
    build = client.get(f"/api/build?cpu={ryzen_7600}&motherboard={missing}").json()

    assert build["parts"]["cpu"]["id"] == ryzen_7600
    assert build["parts"]["motherboard"] is None


def test_each_listed_product_is_judged_with_the_rest_of_the_build(client, catalog, ryzen_7600):
    supported = [("Ryzen 7000", "Works with every BIOS version", "")]
    catalog("motherboard", "Fits", socket="AM5", bios_support=supported)
    catalog("motherboard", "Wrong socket", socket="AM4", bios_support=supported)
    catalog("motherboard", "Never", socket="AM5", bios_support=[("Ryzen 7000", "Never works", "")])
    chosen = catalog("motherboard", "Not recorded", socket="AM5")

    # The motherboard already in the Build would be replaced, so it is not judged against.
    products = client.get(
        f"/api/products?category=motherboard&cpu={ryzen_7600}&motherboard={chosen}"
    ).json()

    assert {product["name"]: product["compatibility"]["outcome"] for product in products} == {
        "Fits": "compatible",
        "Wrong socket": "incompatible",
        "Never": "incompatible",
        "Not recorded": "unknown",
    }


def test_a_build_can_start_from_the_motherboard(client, catalog, ryzen_7600):
    board = catalog("motherboard", "B450 TOMAHAWK", socket="AM4")

    [cpu] = client.get(f"/api/products?category=cpu&motherboard={board}").json()

    assert cpu["compatibility"]["outcome"] == "incompatible"
    assert cpu["compatibility"]["verdicts"][0]["reason"] == "socket_mismatch"


def test_memory_and_every_storage_drive_are_judged_with_the_motherboard(client, catalog):
    board = catalog(
        "motherboard",
        "PRO B650M-A WIFI",
        memory_type="DDR5",
        memory_slots="4",
        max_memory_gb="128",
        m2_slots="1",
        sata_ports="4",
    )
    memory = catalog("memory", "DDR4 kit", memory_type="DDR4", modules="2", capacity_gb="256")
    first = catalog("storage", "990 PRO", connection="M.2")
    second = catalog("storage", "990 EVO", connection="M.2")

    build = client.get(
        f"/api/build?motherboard={board}&memory={memory}&storage={first}&storage={second}"
    ).json()

    assert build["parts"]["memory"]["name"] == "DDR4 kit"
    assert [drive["name"] for drive in build["parts"]["storage"]] == ["990 PRO", "990 EVO"]
    assert build["compatibility"] == {
        "outcome": "incompatible",
        "verdicts": [
            {
                "rule": "memory_type",
                "outcome": "incompatible",
                "reason": "memory_type_mismatch",
                "values": {"memory_type": "DDR4", "motherboard_memory_type": "DDR5"},
            },
            {
                "rule": "memory_fit",
                "outcome": "incompatible",
                "reason": "too_much_memory",
                "values": {
                    "modules": "2",
                    "memory_slots": "4",
                    "capacity_gb": "256",
                    "max_memory_gb": "128",
                },
            },
            {
                "rule": "storage_slots",
                "outcome": "incompatible",
                "reason": "not_enough_m2_slots",
                "values": {
                    "m2_drives": "2",
                    "m2_slots": "1",
                    "sata_drives": "0",
                    "sata_ports": "4",
                },
            },
        ],
    }


def test_the_same_drive_can_be_added_twice(client, catalog):
    board = catalog("motherboard", "PRO B650M-A WIFI", m2_slots="1")
    drive = catalog("storage", "990 PRO", connection="M.2")

    once = client.get(f"/api/build?motherboard={board}&storage={drive}").json()
    twice = client.get(f"/api/build?motherboard={board}&storage={drive}&storage={drive}").json()

    assert once["compatibility"]["outcome"] == "compatible"
    assert [part["id"] for part in twice["parts"]["storage"]] == [drive, drive]
    assert twice["compatibility"]["outcome"] == "incompatible"


def test_more_storage_drives_take_no_more_queries(client, catalog, django_assert_num_queries):
    drives = [catalog("storage", name) for name in ("One", "Two", "Three")]
    url = "/api/build?" + "&".join(f"storage={drive}" for drive in drives)

    # The drives, then their Offers.
    with django_assert_num_queries(2):
        assert len(client.get(url).json()["parts"]["storage"]) == 3


@pytest.mark.parametrize("missing", [0, 999, 10**30])
def test_a_drive_that_no_longer_exists_keeps_its_place(client, catalog, missing):
    drive = catalog("storage", "990 PRO")

    build = client.get(f"/api/build?storage={missing}&storage={drive}").json()

    gone, kept = build["parts"]["storage"]
    assert gone is None
    assert kept["id"] == drive


def test_a_listed_drive_is_judged_in_addition_to_those_in_the_build(client, catalog):
    board = catalog("motherboard", "PRO B650M-A WIFI", m2_slots="1", sata_ports="4")
    chosen = catalog("storage", "990 PRO", connection="M.2")
    catalog("storage", "870 EVO", connection="SATA")

    products = client.get(
        f"/api/products?category=storage&motherboard={board}&storage={chosen}"
    ).json()

    assert {product["name"]: product["compatibility"]["outcome"] for product in products} == {
        "990 PRO": "incompatible",
        "870 EVO": "compatible",
    }


def test_a_listed_drive_is_not_blamed_for_drives_that_use_other_slots(client, catalog):
    board = catalog("motherboard", "PRO B650M-A WIFI", m2_slots="1", sata_ports="1")
    chosen = catalog("storage", "990 PRO", connection="M.2")
    catalog("storage", "870 EVO", connection="SATA")
    catalog("storage", "860 EVO M.2", connection="M.2 SATA")
    catalog("storage", "Not recorded")

    # Two M.2 drives are already one too many.
    products = client.get(
        f"/api/products?category=storage&motherboard={board}&storage={chosen}&storage={chosen}"
    ).json()

    assert {product["name"]: product["compatibility"]["outcome"] for product in products} == {
        "990 PRO": "incompatible",
        "860 EVO M.2": "incompatible",
        "870 EVO": "compatible",
        "Not recorded": "unknown",
    }


def test_a_listed_motherboard_is_judged_with_every_drive(client, catalog):
    drives = [catalog("storage", name, connection="M.2") for name in ("990 PRO", "990 EVO")]
    catalog("motherboard", "One slot", m2_slots="1")
    catalog("motherboard", "Two slots", m2_slots="2")

    products = client.get(
        f"/api/products?category=motherboard&storage={drives[0]}&storage={drives[1]}"
    ).json()

    assert {product["name"]: product["compatibility"]["outcome"] for product in products} == {
        "One slot": "incompatible",
        "Two slots": "compatible",
    }


def test_a_listed_product_is_not_blamed_for_a_problem_between_other_parts(
    client, catalog, ryzen_7600
):
    board = catalog("motherboard", "B450 TOMAHAWK", socket="AM4", memory_type="DDR4")
    catalog("memory", "DDR5 kit", memory_type="DDR5")

    [memory] = client.get(
        f"/api/products?category=memory&cpu={ryzen_7600}&motherboard={board}"
    ).json()

    rules = [verdict["rule"] for verdict in memory["compatibility"]["verdicts"]]
    assert rules == ["memory_type", "memory_fit"]


def test_a_case_and_cooler_are_judged_with_the_rest_of_the_build(client, catalog):
    parts = {
        "cpu": catalog("cpu", "CPU", socket="AM5"),
        "motherboard": catalog("motherboard", "Board", form_factor="ATX"),
        "case": catalog(
            "case", "Case", largest_motherboard="Micro-ATX", max_cooler_height_mm="150"
        ),
        "cooler": catalog("cooler", "Cooler", cooler_type="air", sockets=["AM4"], height_mm="155"),
    }

    build = client.get("/api/build", parts).json()

    assert {category: build["parts"][category]["id"] for category in parts} == parts
    verdicts = {verdict["rule"]: verdict for verdict in build["compatibility"]["verdicts"]}
    assert verdicts["motherboard_size"]["reason"] == "motherboard_too_large"
    assert verdicts["cooler_socket"]["reason"] == "cooler_does_not_support_socket"
    assert verdicts["cooler_size"]["reason"] == "cooler_too_tall"
    assert verdicts["cooler_size"]["values"] == {"height_mm": "155", "max_cooler_height_mm": "150"}


def test_a_liquid_cooler_is_judged_by_its_radiator(client, catalog):
    case = catalog("case", "Case", max_radiator_120_mm="360", max_radiator_140_mm="0")
    catalog("cooler", "Fits", cooler_type="liquid", radiator_mm="240")
    catalog("cooler", "Too wide", cooler_type="liquid", radiator_mm="280")

    coolers = client.get(f"/api/products?category=cooler&case={case}").json()

    assert {cooler["name"]: cooler["compatibility"]["outcome"] for cooler in coolers} == {
        "Fits": "compatible",
        "Too wide": "incompatible",
    }


@pytest.mark.parametrize(
    ("cooler_included", "expected"),
    [("false", ["no_cooler"]), ("", ["cooler_may_be_needed"]), ("true", [])],
)
def test_a_build_without_a_cooler_has_a_reminder(client, catalog, cooler_included, expected):
    cpu = catalog("cpu", "CPU", cooler_included=cooler_included, integrated_graphics="true")
    cooler = catalog("cooler", "Cooler")

    without = client.get(f"/api/build?cpu={cpu}").json()
    with_cooler = client.get(f"/api/build?cpu={cpu}&cooler={cooler}").json()

    assert without["reminders"] == expected
    assert without["compatibility"] is None
    assert with_cooler["reminders"] == []


@pytest.fixture
def limits(settings):
    settings.COMPATIBILITY_LIMITS = Limits(tight_fit_mm=20, power_margin_percent=50)


def test_a_graphics_card_and_power_supply_are_judged_with_the_configured_limits(
    client, catalog, limits
):
    parts = {
        "cpu": catalog("cpu", "CPU", tdp_watts="125", integrated_graphics="false"),
        "graphics_card": catalog("graphics_card", "Card", length_mm="315", power_watts="300"),
        "power_supply": catalog("power_supply", "Supply", capacity_watts="700"),
        "case": catalog("case", "Case", max_graphics_card_mm="330"),
    }

    build = client.get("/api/build", parts).json()

    assert {category: build["parts"][category]["id"] for category in parts} == parts
    assert build["compatibility"] == {
        "outcome": "warning",
        "verdicts": [
            {
                "rule": "graphics_card_length",
                "outcome": "warning",
                "reason": "graphics_card_fits_tightly",
                "values": {"length_mm": "315", "max_graphics_card_mm": "330"},
            },
            {
                "rule": "power_supply_wattage",
                "outcome": "warning",
                "reason": "little_power_to_spare",
                "values": {
                    "capacity_watts": "700",
                    "estimated_watts": "500",
                    "recommended_watts": "750",
                },
            },
        ],
    }


def test_listed_graphics_cards_are_judged_with_the_configured_limits(client, catalog, limits):
    case = catalog("case", "Case", max_graphics_card_mm="330")
    for name, length in [("Short", "310"), ("Tight", "311"), ("Long", "331"), ("Blank", "")]:
        catalog("graphics_card", name, length_mm=length)

    cards = client.get(f"/api/products?category=graphics_card&case={case}").json()

    assert {card["name"]: card["compatibility"]["outcome"] for card in cards} == {
        "Short": "compatible",
        "Tight": "warning",
        "Long": "incompatible",
        "Blank": "unknown",
    }


@pytest.mark.parametrize(
    ("integrated_graphics", "expected"),
    [("false", ["no_display_output"]), ("", ["graphics_card_may_be_needed"]), ("true", [])],
)
def test_a_build_that_cannot_produce_a_picture_has_a_reminder(
    client, catalog, integrated_graphics, expected
):
    cpu = catalog("cpu", "CPU", integrated_graphics=integrated_graphics, cooler_included="true")
    card = catalog("graphics_card", "Card")

    without = client.get(f"/api/build?cpu={cpu}").json()
    with_card = client.get(f"/api/build?cpu={cpu}&graphics_card={card}").json()

    assert without["reminders"] == expected
    assert without["compatibility"] is None
    assert with_card["reminders"] == []


def test_a_build_names_the_categories_still_missing(client, catalog):
    cpu = catalog("cpu", "CPU", cooler_included="true", integrated_graphics="false")
    drive = catalog("storage", "990 PRO")

    empty = client.get("/api/build").json()
    started = client.get(f"/api/build?cpu={cpu}&storage={drive}&memory=999").json()

    assert empty["missing"] == [
        "cpu",
        "motherboard",
        "memory",
        "graphics_card",
        "storage",
        "power_supply",
        "case",
        "cooler",
    ]
    assert started["missing"] == ["motherboard", "memory", "graphics_card", "power_supply", "case"]


def test_judging_more_coolers_takes_no_more_queries(
    client, catalog, ryzen_7600, django_assert_num_queries
):
    for name in ("One", "Two", "Three"):
        catalog("cooler", name, sockets=["AM4", "AM5"])

    # The Build's CPU and its Offers, then the coolers, their sockets, and their Offers.
    with django_assert_num_queries(5):
        assert len(client.get(f"/api/products?category=cooler&cpu={ryzen_7600}").json()) == 3


def test_products_are_not_judged_without_a_build(client, ryzen_7600):
    [cpu] = client.get("/api/products?category=cpu").json()

    assert cpu["compatibility"] is None


def test_judging_more_products_takes_no_more_queries(
    client, catalog, ryzen_7600, django_assert_num_queries
):
    supported = [("Ryzen 7000", "Works with every BIOS version", "")]
    url = f"/api/products?category=motherboard&cpu={ryzen_7600}"
    for name in ("One", "Two", "Three"):
        catalog("motherboard", name, socket="AM5", bios_support=supported)

    # The Build's CPU and its Offers, then the motherboards, their BIOS support, its CPU
    # generations, and the motherboards' Offers.
    with django_assert_num_queries(6):
        assert len(client.get(url).json()) == 3
