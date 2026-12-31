"""The maintainer enters Products through the admin; visitors read them through the public API."""

import pytest

from .conftest import REQUIRED

pytestmark = pytest.mark.django_db


def test_a_cpu_entered_in_the_admin_can_be_browsed(maintainer, client):
    maintainer.add_product("cpu", name="Ryzen 5 7600", socket="AM5", cores="6")

    [product] = client.get("/api/products?category=cpu").json()

    assert product["name"] == "Ryzen 5 7600"
    assert product["category"] == "cpu"
    assert product["specs"]["socket"] == "AM5"
    assert product["specs"]["cores"] == 6


def test_a_category_lists_only_its_own_products(maintainer, client):
    maintainer.add_product("cpu", name="Ryzen 5 7600")
    maintainer.add_product("motherboard", name="PRO B650M-A WIFI", socket="AM5", memory_type="DDR5")

    [product] = client.get("/api/products?category=motherboard").json()

    assert product["name"] == "PRO B650M-A WIFI"
    assert product["category"] == "motherboard"
    assert product["specs"]["socket"] == "AM5"
    assert product["specs"]["memory_type"] == "DDR5"


def test_a_memory_kit_entered_in_the_admin_can_be_browsed(maintainer, client):
    maintainer.add_product(
        "memory",
        memory_type="DDR5",
        modules="2",
        capacity_gb="32",
        speed_mts="6000",
        cas_latency="30",
    )

    [product] = client.get("/api/products?category=memory").json()

    assert product["category"] == "memory"
    assert product["specs"] == {
        "memory_type": "DDR5",
        "modules": 2,
        "capacity_gb": 32,
        "speed_mts": 6000,
        "cas_latency": 30,
    }


def test_a_storage_drive_entered_in_the_admin_can_be_browsed(maintainer, client):
    maintainer.add_product("storage", storage_type="SSD", connection="M.2", capacity_gb="2000")

    [product] = client.get("/api/products?category=storage").json()

    assert product["category"] == "storage"
    assert product["specs"] == {"storage_type": "SSD", "connection": "M.2", "capacity_gb": 2000}


@pytest.mark.parametrize("category", REQUIRED)
def test_specs_left_blank_in_the_admin_are_missing(maintainer, client, category):
    maintainer.add_product(category)

    [product] = client.get(f"/api/products?category={category}").json()

    assert product["specs"]
    assert set(product["specs"].values()) == {None}


def test_zero_and_no_are_known_values(maintainer, client):
    maintainer.add_product("cpu", integrated_graphics="false")
    maintainer.add_product("motherboard", sata_ports="0")

    [cpu] = client.get("/api/products?category=cpu").json()
    [motherboard] = client.get("/api/products?category=motherboard").json()

    assert cpu["specs"]["integrated_graphics"] is False
    assert motherboard["specs"]["sata_ports"] == 0


def test_a_graphics_card_entered_in_the_admin_can_be_browsed(maintainer, client):
    maintainer.add_chipset("RTX 5070")
    maintainer.add_product(
        "graphics_card", chipset="RTX 5070", memory_gb="12", length_mm="282", power_watts="250"
    )

    [card] = client.get("/api/products?category=graphics_card").json()

    assert card["category"] == "graphics_card"
    assert card["specs"] == {
        "chipset": "RTX 5070",
        "memory_gb": 12,
        "length_mm": 282,
        "power_watts": 250,
    }
    assert client.get(f"/api/products/{card['id']}").json() == card


def test_a_power_supply_entered_in_the_admin_can_be_browsed(maintainer, client):
    maintainer.add_product("power_supply", capacity_watts="750")

    [supply] = client.get("/api/products?category=power_supply").json()

    assert supply["category"] == "power_supply"
    assert supply["specs"] == {"capacity_watts": 750}
    assert client.get(f"/api/products/{supply['id']}").json() == supply


def test_the_graphics_cards_that_share_a_chipset_can_be_listed(maintainer, client):
    maintainer.add_chipset("RTX 5070")
    maintainer.add_chipset("RTX 5070 Ti")
    maintainer.add_product("graphics_card", part_number="ONE", chipset="RTX 5070")
    maintainer.add_product(
        "graphics_card", manufacturer="MSI", part_number="TWO", chipset="RTX 5070"
    )
    maintainer.add_product("graphics_card", part_number="OTHER", chipset="RTX 5070 Ti")
    maintainer.add_product("graphics_card", part_number="NOT RECORDED")

    def listed(chipset):
        query = {"category": "graphics_card", "chipset": chipset}
        return [card["part_number"] for card in client.get("/api/products", query).json()]

    assert listed("RTX 5070") == ["ONE", "TWO"]
    assert listed("RTX 4070") == []


def test_only_graphics_cards_can_be_listed_by_chipset(client):
    assert client.get("/api/products?category=cpu&chipset=RTX 5070").status_code == 422


def test_a_case_entered_in_the_admin_can_be_browsed(maintainer, client):
    maintainer.add_product(
        "case",
        largest_motherboard="E-ATX",
        max_graphics_card_mm="392",
        max_cooler_height_mm="180",
        max_radiator_120_mm="360",
        max_radiator_140_mm="0",
    )

    [case] = client.get("/api/products?category=case").json()

    assert case["category"] == "case"
    assert case["specs"] == {
        "largest_motherboard": "E-ATX",
        "max_graphics_card_mm": 392,
        "max_cooler_height_mm": 180,
        "max_radiator_120_mm": 360,
        "max_radiator_140_mm": 0,
    }


def test_air_and_liquid_coolers_entered_in_the_admin_can_be_browsed(maintainer, client):
    maintainer.add_product(
        "cooler", part_number="AIR", cooler_type="air", sockets=["AM5"], height_mm="155"
    )
    maintainer.add_product(
        "cooler", part_number="LIQUID", cooler_type="liquid", sockets=["AM4"], radiator_mm="360"
    )

    coolers = client.get("/api/products?category=cooler").json()

    assert {cooler["part_number"]: cooler["specs"] for cooler in coolers} == {
        "AIR": {"cooler_type": "air", "sockets": ["AM5"], "height_mm": 155, "radiator_mm": None},
        "LIQUID": {
            "cooler_type": "liquid",
            "sockets": ["AM4"],
            "height_mm": None,
            "radiator_mm": 360,
        },
    }


def test_a_product_can_be_opened(maintainer, client):
    maintainer.add_product("cpu", part_number="100-100001015BOX", socket="AM5")
    maintainer.add_product("motherboard", part_number="7D77-001R", form_factor="Micro-ATX")
    maintainer.add_product("case", max_radiator_120_mm="360")
    maintainer.add_product("cooler", sockets=["AM4", "AM5"])

    for category, spec, value in [
        ("cpu", "socket", "AM5"),
        ("motherboard", "form_factor", "Micro-ATX"),
        ("case", "max_radiator_120_mm", 360),
        ("cooler", "sockets", ["AM4", "AM5"]),
    ]:
        [listed] = client.get(f"/api/products?category={category}").json()
        opened = client.get(f"/api/products/{listed['id']}").json()

        assert opened == listed
        assert opened["specs"][spec] == value


def test_an_unknown_product_is_not_found(client):
    assert client.get("/api/products/999").status_code == 404


def test_an_unknown_category_is_rejected(client):
    assert client.get("/api/products?category=laptop").status_code == 422
