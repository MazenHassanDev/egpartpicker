"""A Build costs the sum of the cheapest in-stock Offer for each of its Products."""

import pytest

from .el_badr_site import (
    ASUS_B850M,
    GIGABYTE_B760M,
    HOME,
    MSI_H610M,
    RYZEN_3600,
    RYZEN_9850X3D,
    by_address,
    remove_msi_h610m,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def sold_as(el_badr, maintainer, client):
    """Adds a Product, matches crawled Listings to it, and returns its id."""
    el_badr.crawl()
    listings = by_address(maintainer.listings())

    def add(category, *addresses):
        maintainer.add_product(category, part_number="SOLD")
        for address in addresses:
            maintainer.review(listings[address], product="SOLD")
        [product] = client.get(f"/api/products?category={category}").json()
        return product["id"]

    return add


def test_the_total_is_the_cheapest_in_stock_offer_for_each_part(client, sold_as):
    # The Ryzen 5 3600 Listing is cheaper, at 3,500, but out of stock.
    cpu = sold_as("cpu", RYZEN_3600, RYZEN_9850X3D)
    motherboard = sold_as("motherboard", ASUS_B850M, MSI_H610M)

    price = client.get(f"/api/build?cpu={cpu}&motherboard={motherboard}").json()["price"]

    assert price["total_egp"] == "30498.00"
    assert price["offers"]["cpu"]["price_egp"] == "26499.00"
    assert price["offers"]["cpu"]["url"] == HOME + RYZEN_9850X3D
    assert price["offers"]["motherboard"]["price_egp"] == "3999.00"
    assert price["offers"]["motherboard"]["retailer"] == "El Badr"
    assert price["offers"]["motherboard"]["checked_at"]
    assert price["some_parts_unpriced"] is False


def test_a_part_with_no_offer_in_stock_stays_in_the_build_without_a_price(client, sold_as):
    cpu = sold_as("cpu", RYZEN_3600)
    motherboard = sold_as("motherboard", MSI_H610M)

    build = client.get(f"/api/build?cpu={cpu}&motherboard={motherboard}").json()

    assert build["parts"]["cpu"]["id"] == cpu
    assert build["price"]["offers"]["cpu"] is None
    assert build["price"]["total_egp"] == "3999.00"
    assert build["price"]["some_parts_unpriced"] is True


@pytest.mark.parametrize("listings", [[], [GIGABYTE_B760M]], ids=["no Offer", "no price shown"])
def test_a_build_without_any_price_has_no_total(client, sold_as, listings):
    motherboard = sold_as("motherboard", *listings)

    price = client.get(f"/api/build?motherboard={motherboard}").json()["price"]

    assert price["total_egp"] is None
    assert price["some_parts_unpriced"] is True


def test_an_unavailable_offer_is_not_counted(client, sold_as, el_badr, settings):
    settings.MISSED_CRAWLS_BEFORE_UNAVAILABLE = 1
    motherboard = sold_as("motherboard", MSI_H610M, ASUS_B850M)
    remove_msi_h610m(el_badr)

    el_badr.crawl()

    price = client.get(f"/api/build?motherboard={motherboard}").json()["price"]
    # The MSI Listing was cheaper, at 3,999.
    assert price["total_egp"] == "11999.00"
    assert price["offers"]["motherboard"]["url"] == HOME + ASUS_B850M


def test_an_empty_build_has_no_total_and_nothing_unpriced(client):
    assert client.get("/api/build").json()["price"] == {
        "total_egp": None,
        "offers": {"cpu": None, "motherboard": None, "case": None, "cooler": None},
        "some_parts_unpriced": False,
    }
