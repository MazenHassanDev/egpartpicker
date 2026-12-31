"""The maintainer curates Products in the admin."""

import pytest
from django.test import Client

from .conftest import REQUIRED

pytestmark = pytest.mark.django_db


def only_product(client, category):
    [product] = client.get(f"/api/products?category={category}").json()
    return product


def test_the_admin_requires_a_login():
    response = Client().get("/admin/catalog/cpu/add/")

    assert response.status_code == 302
    assert response.url.startswith("/admin/login/")


@pytest.mark.parametrize("category", ["cpu", "motherboard"])
def test_a_product_can_be_edited(maintainer, client, category):
    maintainer.add_product(category, part_number="WRONG", socket="AM4")
    product_id = only_product(client, category)["id"]

    maintainer.edit_product(category, product_id, part_number="RIGHT", socket="AM5")

    product = only_product(client, category)
    assert product["id"] == product_id
    assert product["part_number"] == "RIGHT"
    assert product["specs"]["socket"] == "AM5"


@pytest.mark.parametrize(
    ("category", "spec", "wrong", "right"),
    [("memory", "memory_type", "DDR4", "DDR5"), ("storage", "connection", "SATA", "M.2")],
)
def test_memory_and_storage_can_be_edited(maintainer, client, category, spec, wrong, right):
    maintainer.add_product(category, **{spec: wrong})
    product_id = only_product(client, category)["id"]

    maintainer.edit_product(category, product_id, **{spec: right})

    assert only_product(client, category)["specs"][spec] == right


@pytest.mark.parametrize("category", ["cpu", "motherboard", "memory", "storage"])
def test_a_categorys_products_are_listed_in_the_admin(maintainer, category):
    maintainer.add_product(category, part_number="LISTED")

    page = maintainer.browser.get(f"/admin/catalog/{category}/")

    assert "LISTED" in page.content.decode()


def test_a_spec_can_be_cleared_again(maintainer, client):
    maintainer.add_product("motherboard", memory_type="DDR5", memory_slots="4")
    product_id = only_product(client, "motherboard")["id"]

    maintainer.edit_product("motherboard", product_id, memory_type="", memory_slots="")

    specs = only_product(client, "motherboard")["specs"]
    assert specs["memory_type"] is None
    assert specs["memory_slots"] is None


def test_supported_sockets_can_be_changed_and_cleared(maintainer, client):
    maintainer.add_product("cooler", sockets=["AM4"])
    product_id = only_product(client, "cooler")["id"]

    maintainer.edit_product("cooler", product_id, sockets=["AM4", "AM5"])
    assert only_product(client, "cooler")["specs"]["sockets"] == ["AM4", "AM5"]

    maintainer.edit_product("cooler", product_id, sockets=[])
    assert only_product(client, "cooler")["specs"]["sockets"] is None


@pytest.mark.parametrize(
    "specs",
    [
        {"cooler_type": "air", "radiator_mm": "240"},
        {"cooler_type": "liquid", "height_mm": "155"},
    ],
)
def test_a_cooler_has_only_the_size_of_its_type(maintainer, specs):
    response = maintainer.submit_new_product("cooler", **specs)

    assert response.status_code == 200
    assert "cooler" in str(response.context["errors"])


@pytest.mark.parametrize("category", REQUIRED)
def test_the_list_of_each_category_can_be_searched(maintainer, category):
    maintainer.add_product(category, part_number="FINDME")

    assert len(maintainer.products(category, q="findme")) == 1
    assert maintainer.products(category, q="other") == []


@pytest.mark.parametrize("category", REQUIRED)
def test_where_specs_came_from_is_kept(maintainer, client, category):
    maintainer.add_product(category, spec_sources="https://example.com/datasheet")
    product_id = only_product(client, category)["id"]

    form = maintainer.form_values(category, product_id)

    assert form["spec_sources"] == "https://example.com/datasheet"


def test_a_part_number_identifies_one_product(maintainer, client):
    maintainer.add_product("cpu", manufacturer="AMD", part_number="100-100001015BOX")

    repeated = maintainer.submit_new_product(
        "cpu", manufacturer="amd", part_number="100-100001015box"
    )

    assert repeated.status_code == 200
    assert "already exists" in str(repeated.context["errors"])
    only_product(client, "cpu")


def test_a_part_number_is_required(maintainer):
    response = maintainer.submit_new_product("cpu", part_number="")

    assert "part_number" in response.context["adminform"].form.errors


def test_a_new_socket_needs_only_new_data(maintainer, client):
    maintainer.browser.post("/admin/catalog/socket/add/", {"name": "AM6"})

    maintainer.add_product("cpu", socket="AM6")

    assert only_product(client, "cpu")["specs"]["socket"] == "AM6"


def test_a_cpu_generation_is_kept(maintainer, client):
    maintainer.add_cpu_generation("Ryzen 7000")

    maintainer.add_product("cpu", generation="Ryzen 7000")

    assert only_product(client, "cpu")["specs"]["generation"] == "Ryzen 7000"


@pytest.mark.parametrize("level", ["Works with every BIOS version", "Never works"])
def test_a_minimum_bios_version_only_goes_with_needing_one(maintainer, level):
    maintainer.add_cpu_generation("Ryzen 7000")

    response = maintainer.submit_new_product(
        "motherboard", bios_support=[("Ryzen 7000", level, "7D77v1D")]
    )

    assert response.status_code == 200
    assert "minimum version" in str(response.context["errors"])


def test_bios_support_is_recorded_once_per_cpu_generation(maintainer):
    maintainer.add_cpu_generation("Ryzen 7000")

    response = maintainer.submit_new_product(
        "motherboard",
        bios_support=[
            ("Ryzen 7000", "Never works", ""),
            ("Ryzen 7000", "Works with every BIOS version", ""),
        ],
    )

    assert response.status_code == 200
    assert response.context["errors"]


def test_a_graphics_card_can_be_moved_to_another_chipset(maintainer, client):
    maintainer.add_chipset("RTX 5070")
    maintainer.add_chipset("RTX 5070 Ti")
    maintainer.add_product("graphics_card", chipset="RTX 5070")
    product_id = only_product(client, "graphics_card")["id"]

    maintainer.edit_product("graphics_card", product_id, chipset="RTX 5070 Ti")

    assert only_product(client, "graphics_card")["specs"]["chipset"] == "RTX 5070 Ti"


def test_a_power_supply_can_be_edited(maintainer, client):
    maintainer.add_product("power_supply", capacity_watts="650")
    product_id = only_product(client, "power_supply")["id"]

    maintainer.edit_product("power_supply", product_id, capacity_watts="750")

    assert only_product(client, "power_supply")["specs"]["capacity_watts"] == 750
