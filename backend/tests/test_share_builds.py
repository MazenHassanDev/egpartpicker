"""Anyone can create a link to a Build, which stays as it was but shows current prices."""

import re

import pytest

from .el_badr_site import ASUS_B850M, HOME, MSI_H610M, RYZEN_9850X3D, remove_msi_h610m

pytestmark = pytest.mark.django_db


def share(client, **chosen):
    return client.post("/api/shared-builds", chosen, content_type="application/json")


def open_shared(client, shared):
    response = client.get(f"/api/shared-builds/{shared.json()['id']}")
    assert response.status_code == 200
    return response.json()


def test_a_shared_build_shows_its_parts_compatibility_and_price(client, sold_as):
    cpu = sold_as("cpu", RYZEN_9850X3D, socket="AM5")
    motherboard = sold_as("motherboard", ASUS_B850M, socket="AM4")

    shared = share(client, cpu=cpu, motherboard=motherboard)

    assert shared.status_code == 201
    build = open_shared(client, shared)
    assert build["parts"]["cpu"]["id"] == cpu
    assert build["parts"]["motherboard"]["id"] == motherboard
    assert build["parts"]["storage"] == []
    assert build["compatibility"]["outcome"] == "incompatible"
    assert build["price"]["total_egp"] == "38498.00"


def test_a_shared_build_shows_current_prices_and_keeps_a_product_no_longer_sold(
    client, sold_as, el_badr, settings
):
    settings.MISSED_CRAWLS_BEFORE_UNAVAILABLE = 1
    cpu = sold_as("cpu", RYZEN_9850X3D)
    motherboard = sold_as("motherboard", MSI_H610M)
    shared = share(client, cpu=cpu, motherboard=motherboard)
    assert open_shared(client, shared)["price"]["total_egp"] == "30498.00"

    remove_msi_h610m(el_badr)
    el_badr.crawl()

    build = open_shared(client, shared)
    assert build["parts"]["motherboard"]["id"] == motherboard
    [offer] = build["parts"]["motherboard"]["offers"]
    assert offer["available"] is False
    assert offer["url"] == HOME + MSI_H610M
    assert build["price"]["total_egp"] == "26499.00"
    assert build["price"]["some_parts_unpriced"] is True


def test_storage_drives_keep_their_order_and_number(client, maintainer):
    for part_number in ["FIRST", "SECOND"]:
        maintainer.add_product("storage", part_number=part_number)
    ids = {
        drive["part_number"]: drive["id"]
        for drive in client.get("/api/products?category=storage").json()
    }

    shared = share(client, storage=[ids["SECOND"], ids["FIRST"], ids["SECOND"]])

    drives = open_shared(client, shared)["parts"]["storage"]
    assert [drive["part_number"] for drive in drives] == ["SECOND", "FIRST", "SECOND"]


@pytest.fixture
def cpu(client, maintainer):
    maintainer.add_product("cpu")
    [product] = client.get("/api/products?category=cpu").json()
    return product["id"]


def test_each_link_is_short_and_hard_to_guess(client, cpu):
    ids = {share(client, cpu=cpu).json()["id"] for _ in range(20)}

    assert len(ids) == 20
    # Nothing that an app could leave out when it turns the address into a link.
    assert all(re.fullmatch("[A-Za-z0-9]{12}", shared_id) for shared_id in ids)


@pytest.mark.parametrize("method", ["put", "patch", "post", "delete"])
def test_a_shared_build_cannot_be_changed(client, cpu, method):
    shared = share(client, cpu=cpu)

    address = f"/api/shared-builds/{shared.json()['id']}"
    response = getattr(client, method)(address, {}, content_type="application/json")

    assert response.status_code == 405
    assert open_shared(client, shared)["parts"]["cpu"]["id"] == cpu


def test_a_product_in_a_shared_build_cannot_be_deleted(client, maintainer, cpu):
    shared = share(client, cpu=cpu)

    maintainer.browser.post(f"/admin/catalog/cpu/{cpu}/delete/", {"post": "yes"})

    assert open_shared(client, shared)["parts"]["cpu"]["id"] == cpu


def test_a_build_with_nothing_in_it_cannot_be_shared(client):
    assert share(client).status_code == 422


def test_a_build_is_not_shared_without_a_part_that_no_longer_exists(client, cpu):
    # The link would otherwise show a different Build from the one on screen.
    assert share(client, cpu=cpu, motherboard=cpu + 1000).status_code == 422
    assert share(client, cpu=cpu, storage=[cpu + 1000]).status_code == 422


def test_a_build_with_an_absurd_number_of_drives_cannot_be_shared(client, maintainer):
    maintainer.add_product("storage")
    [drive] = client.get("/api/products?category=storage").json()

    assert share(client, storage=[drive["id"]] * 50).status_code == 201
    assert share(client, storage=[drive["id"]] * 51).status_code == 422


def test_an_unknown_link_is_not_found(client):
    assert client.get("/api/shared-builds/nothingHere1").status_code == 404
