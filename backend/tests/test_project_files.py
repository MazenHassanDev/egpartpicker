"""The project's own files of Products, and what depends on them.

Adding every Product takes seconds, so the tests here share them. Keep tests that need all of them
in this file, and others out of it.
"""

import csv

import pytest
from django.core.management import call_command
from django.db import transaction

from catalog.management.commands.add_products import DATA, FILES
from catalog.matching import match_automatically
from catalog.research import compare, read_findings

from .test_add_products import bios_verdict, products
from .test_match_automatically import is_matched, new_listing


@pytest.fixture(scope="module", autouse=True)
def every_product(django_db_setup, django_db_blocker):
    """Added once. What a test changes is undone after it, and these after the last one."""
    with django_db_blocker.unblock(), transaction.atomic():
        call_command("add_products")
        yield
        transaction.set_rollback(True)


# After the Products are added, each test gets a transaction of its own inside that one.
pytestmark = pytest.mark.django_db


def in_file(name):
    with (DATA / name).open(encoding="utf-8", newline="") as lines:
        return list(csv.DictReader(lines))


def test_the_projects_own_files_can_be_added_twice(client):
    call_command("add_products")  # They are there already.

    for category, file in (
        ("cpu", "cpus.csv"),
        ("motherboard", "motherboards.csv"),
        ("memory", "memory.csv"),
        ("graphics_card", "graphics_cards.csv"),
        ("storage", "storage.csv"),
        ("power_supply", "power_supplies.csv"),
        ("case", "cases.csv"),
        ("cooler", "coolers.csv"),
    ):
        rows = in_file(file)
        added = products(client, category)
        assert {one["part_number"] for one in added} == {row["part_number"] for row in rows}
        assert all(row["sources"] for row in rows)


@pytest.mark.parametrize(
    ("cpu", "board", "verdict"),
    [
        # As ASUS's support page for each board says.
        ("Ryzen 5 3600", "PRIME B550M-K", ("compatible", None)),
        ("Ryzen 7 5800X3D", "PRIME B550M-K", ("warning", "2603")),
        ("Ryzen 3 3200G", "PRIME B550M-K", ("unknown", None)),  # Not on the page.
        ("Ryzen 7 5800X3D", "PRIME A520M-R", ("compatible", None)),
        ("Ryzen 5 7600", "TUF GAMING B650M-PLUS WIFI", ("warning", "0602")),
        ("Ryzen 5 7500X3D", "TUF GAMING B650M-PLUS WIFI", ("unknown", None)),
        ("Ryzen 7 9800X3D", "TUF GAMING B650M-PLUS WIFI", ("warning", "2613")),
        ("Ryzen 7 9800X3D", "PRIME B850M-K", ("compatible", None)),
        ("Ryzen 7 9850X3D", "PRIME B850M-K", ("warning", "1063")),
        ("Core i5-14400F", "PRIME B760M-R D4", ("compatible", None)),
        ("Core i9-14900KS", "PRIME Z790-P", ("warning", "1205")),
        ("Core i9-14900K", "PRIME Z790-P", ("unknown", None)),  # Not on the page.
        ("Core Ultra 9 285K", "PRIME B860M-A WIFI", ("compatible", None)),
        ("Ryzen Threadripper PRO 7985WX", "Pro WS WRX90E-SAGE SE", ("compatible", None)),
        ("Ryzen Threadripper PRO 9975WX", "Pro WS WRX90E-SAGE SE", ("warning", "1106")),
    ],
)
def test_the_projects_own_files_give_real_verdicts(client, cpu, board, verdict):
    assert bios_verdict(client, cpu, board) == verdict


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


def test_clear_el_badr_titles_are_matched_to_what_the_maintainer_chose():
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
def test_unclear_el_badr_titles_stay_in_the_queue(title):
    assert not is_matched(new_listing(title, "cpu", ""))


def test_the_projects_own_findings_agree_with_the_matcher():
    """So a later change to the rules or the files cannot quietly cause a wrong Match."""
    for path in sorted((DATA / "research").glob("*.csv")):
        result = compare(read_findings(path), FILES[path.name].model.CATEGORY)
        assert result.agree
        assert [row["title"] for row, _ in result.disagree] == []


def test_the_projects_own_file_names_known_products():
    call_command("match_by_hand")
