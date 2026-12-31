"""Visitors put together a Build and are told whether its Products work together."""

import pytest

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

    assert empty["parts"] == {"cpu": None, "motherboard": None, "case": None, "cooler": None}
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

    assert {category: part["id"] for category, part in build["parts"].items()} == parts
    verdicts = {verdict["rule"]: verdict for verdict in build["compatibility"]["verdicts"]}
    assert verdicts["motherboard_size"]["reason"] == "motherboard_too_large"
    assert verdicts["cooler_socket"]["reason"] == "cooler_does_not_support_socket"
    assert verdicts["cooler_size"]["reason"] == "cooler_too_tall"
    assert verdicts["cooler_size"]["values"] == {"height_mm": 155, "max_cooler_height_mm": 150}


def test_a_liquid_cooler_is_judged_by_its_radiator(client, catalog):
    case = catalog("case", "Case", max_radiator_120_mm="360", max_radiator_140_mm="0")
    catalog("cooler", "Fits", cooler_type="liquid", radiator_mm="240")
    catalog("cooler", "Too wide", cooler_type="liquid", radiator_mm="280")

    coolers = client.get(f"/api/products?category=cooler&case={case}").json()

    assert {cooler["name"]: cooler["compatibility"]["outcome"] for cooler in coolers} == {
        "Fits": "compatible",
        "Too wide": "incompatible",
    }


def test_a_listed_product_is_not_blamed_for_problems_between_other_parts(
    client, catalog, ryzen_7600
):
    board = catalog("motherboard", "Wrong socket", socket="AM4", form_factor="ATX")
    catalog("case", "Fits", largest_motherboard="ATX")
    chosen = f"cpu={ryzen_7600}&motherboard={board}"

    [case] = client.get(f"/api/products?category=case&{chosen}").json()

    assert client.get(f"/api/build?{chosen}").json()["compatibility"]["outcome"] == "incompatible"
    assert case["compatibility"]["outcome"] == "compatible"


@pytest.mark.parametrize(
    ("cooler_included", "expected"),
    [("false", ["no_cooler"]), ("", ["cooler_may_be_missing"]), ("true", [])],
)
def test_a_build_without_a_cooler_has_a_reminder(client, catalog, cooler_included, expected):
    cpu = catalog("cpu", "CPU", cooler_included=cooler_included)
    cooler = catalog("cooler", "Cooler")

    without = client.get(f"/api/build?cpu={cpu}").json()
    with_cooler = client.get(f"/api/build?cpu={cpu}&cooler={cooler}").json()

    assert without["reminders"] == expected
    assert without["compatibility"] is None
    assert with_cooler["reminders"] == []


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
