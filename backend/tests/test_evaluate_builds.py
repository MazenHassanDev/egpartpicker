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

    assert empty["parts"] == {"cpu": None, "motherboard": None}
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
