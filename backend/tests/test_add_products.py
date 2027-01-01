"""The maintainer adds many Products at once from reviewed files, one for each category."""

import csv

import pytest
from django.core.management import CommandError, call_command

from catalog.management.commands.add_products import DATA, FILES
from catalog.models import Chipset, Cooler

pytestmark = pytest.mark.django_db

RYZEN_7600 = {
    "manufacturer": "AMD",
    "name": "Ryzen 5 7600",
    "part_number": "100-100001015BOX",
    "socket": "AM5",
    "generation": "Ryzen 7000",
    "cores": "6",
    "threads": "12",
    "base_clock_mhz": "3800",
    "boost_clock_mhz": "5100",
    "tdp_watts": "65",
    "integrated_graphics": "yes",
    "cooler_included": "no",
    "sources": "https://example.com/one https://example.com/two",
}
RYZEN_9700X = RYZEN_7600 | {
    "name": "Ryzen 7 9700X",
    "part_number": "100-100001404WOF",
    "generation": "Ryzen 9000",
}
B650M = {
    "manufacturer": "MSI",
    "name": "PRO B650M-A WIFI",
    "part_number": "7D77-001R",
    "socket": "AM5",
    "motherboard_chipset": "B650",
    "form_factor": "Micro-ATX",
    "memory_type": "DDR5",
    "memory_slots": "4",
    "max_memory_gb": "256",
    "m2_slots": "2",
    "sata_ports": "4",
    "bios_support": "Ryzen 7000 = any; Ryzen 9000 = newer 7D77v1D",
    "sources": "https://example.com/board",
}
VENGEANCE = {
    "manufacturer": "Corsair",
    "name": "Vengeance 32GB (2x16GB) DDR5-6000 CL36 Black",
    "part_number": "CMK32GX5M2B6000C36",
    "memory_type": "DDR5",
    "modules": "2",
    "capacity_gb": "32",
    "speed_mts": "6000",
    "cas_latency": "36",
    "sources": "https://example.com/memory",
}
CARD = {
    "manufacturer": "ASUS",
    "name": "Dual GeForce RTX 5060 Ti OC 16GB",
    "part_number": "90YV0MM0-M0NA00",
    "chipset": "RTX 5060 Ti",
    "memory_gb": "16",
    "length_mm": "229",
    "power_watts": "180",
    "sources": "https://example.com/card",
}


NS100 = {
    "manufacturer": "Lexar",
    "name": "NS100 128GB",
    "part_number": "LNS100-128RBNA",
    "storage_type": "SSD",
    "connection": "SATA",
    "capacity_gb": "128",
    "sources": "https://example.com/drive",
}

AIR_COOLER = {
    "manufacturer": "Noctua",
    "name": "NH-U12S redux",
    "part_number": "NH-U12S redux",
    "cooler_type": "air",
    "sockets": "AM4; AM5; LGA1700",
    "height_mm": "158",
    "radiator_mm": "",
    "sources": "https://example.com/air",
}
LIQUID_COOLER = AIR_COOLER | {
    "manufacturer": "Arctic",
    "name": "Liquid Freezer III 280",
    "part_number": "ACFRE00135A",
    "cooler_type": "liquid",
    "height_mm": "",
    "radiator_mm": "280",
    "sources": "https://example.com/liquid",
}


@pytest.fixture
def add_products(tmp_path):
    """Writes the files, and adds what is in them."""

    def add(
        cpus=(),
        motherboards=(),
        memory=(),
        graphics_cards=(),
        storage=(),
        power_supplies=(),
        cases=(),
        coolers=(),
        leave_out=None,
    ):
        for file, rows in (
            ("cpus.csv", cpus),
            ("motherboards.csv", motherboards),
            ("memory.csv", memory),
            ("graphics_cards.csv", graphics_cards),
            ("storage.csv", storage),
            ("power_supplies.csv", power_supplies),
            ("cases.csv", cases),
            ("coolers.csv", coolers),
        ):
            columns = [column for column in FILES[file].columns if column != leave_out]
            with (tmp_path / file).open("w", encoding="utf-8", newline="") as lines:
                writer = csv.DictWriter(lines, columns, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        call_command("add_products", tmp_path)

    return add


def products(client, category):
    return client.get(f"/api/products?category={category}").json()


def bios_verdict(client, cpu_name, board_name):
    """The Outcome and reason that a visitor sees, and the BIOS version needed, if any."""
    [cpu] = [one["id"] for one in products(client, "cpu") if one["name"] == cpu_name]
    [board] = [one["id"] for one in products(client, "motherboard") if one["name"] == board_name]
    build = client.get(f"/api/build?cpu={cpu}&motherboard={board}").json()
    [verdict] = [one for one in build["compatibility"]["verdicts"] if one["rule"] == "bios_support"]
    return verdict["outcome"], verdict["values"].get("minimum_version")


def test_a_cpu_is_added_with_its_specs(add_products, maintainer, client):
    add_products([RYZEN_7600])

    [cpu] = products(client, "cpu")
    assert (cpu["manufacturer"], cpu["name"]) == ("AMD", "Ryzen 5 7600")
    form = maintainer.form_values("cpu", cpu["id"])
    assert form["cores"] == 6
    assert form["boost_clock_mhz"] == 5100
    assert form["integrated_graphics"] is True
    assert form["cooler_included"] is False
    assert form["spec_sources"] == "https://example.com/one\nhttps://example.com/two"
    assert cpu["specs"]["socket"] == "AM5"
    assert cpu["specs"]["generation"] == "Ryzen 7000"


def test_a_motherboard_is_added_with_its_specs(add_products, maintainer, client):
    add_products([RYZEN_7600, RYZEN_9700X], [B650M])

    [board] = products(client, "motherboard")
    assert (board["manufacturer"], board["name"]) == ("MSI", "PRO B650M-A WIFI")
    form = maintainer.form_values("motherboard", board["id"])
    assert form["motherboard_chipset"] == "B650"
    assert form["form_factor"] == "Micro-ATX"
    assert form["memory_type"] == "DDR5"
    assert form["memory_slots"] == 4
    assert form["max_memory_gb"] == 256
    assert form["m2_slots"] == 2
    assert form["sata_ports"] == 4
    assert form["spec_sources"] == "https://example.com/board"
    assert board["specs"]["socket"] == "AM5"


def test_a_storage_drive_is_added_with_its_specs(add_products, maintainer, client):
    add_products(storage=[NS100])

    [drive] = products(client, "storage")
    assert drive["name"] == "NS100 128GB"
    specs = drive["specs"]
    assert specs == {"storage_type": "SSD", "connection": "SATA", "capacity_gb": 128}


def test_a_memory_kit_is_added_with_its_specs(add_products, maintainer, client):
    add_products(memory=[VENGEANCE, VENGEANCE | {"part_number": "OTHER", "cas_latency": ""}])

    kit, unconfirmed = [
        maintainer.form_values("memory", one["id"]) for one in products(client, "memory")
    ]
    assert kit["name"] == "Vengeance 32GB (2x16GB) DDR5-6000 CL36 Black"
    assert kit["memory_type"] == "DDR5"
    assert (kit["modules"], kit["capacity_gb"]) == (2, 32)
    assert (kit["speed_mts"], kit["cas_latency"]) == (6000, 36)
    assert kit["spec_sources"] == "https://example.com/memory"
    assert unconfirmed["cas_latency"] == ""


@pytest.mark.parametrize(
    ("support", "verdict"),
    [
        ("Ryzen 7000 = any", ("compatible", None)),
        ("Ryzen 7000 = newer 7D77v1D", ("warning", "7D77v1D")),
        ("Ryzen 7000 = newer", ("warning", None)),
        ("Ryzen 7000 = never", ("incompatible", None)),
        ("Ryzen 9000 = any", ("unknown", None)),
        ("", ("unknown", None)),
    ],
)
def test_bios_support_gives_a_build_its_verdict(add_products, client, support, verdict):
    add_products([RYZEN_7600, RYZEN_9700X], [B650M | {"bios_support": support}])

    assert bios_verdict(client, "Ryzen 5 7600", "PRO B650M-A WIFI") == verdict


def test_a_blank_spec_is_missing(add_products, maintainer, client):
    add_products(
        [RYZEN_7600 | {"socket": "", "generation": "", "tdp_watts": "", "cooler_included": ""}],
        [B650M | {"form_factor": "", "m2_slots": "", "bios_support": ""}],
    )

    cpu = maintainer.form_values("cpu", products(client, "cpu")[0]["id"])
    board = maintainer.form_values("motherboard", products(client, "motherboard")[0]["id"])
    assert cpu["socket"] == cpu["generation"] == cpu["tdp_watts"] == cpu["cooler_included"] == ""
    assert board["form_factor"] == board["m2_slots"] == ""


def test_an_existing_product_has_only_its_blank_specs_filled_in(add_products, maintainer, client):
    maintainer.add_cpu_generation("Mine")
    maintainer.add_product(
        "cpu", name="My name", part_number="100-100001015box", cores=4, generation="Mine"
    )
    maintainer.add_product(
        "motherboard", name="My board", part_number="7D77-001R", m2_slots=0, spec_sources="Box"
    )

    add_products([RYZEN_7600, RYZEN_9700X], [B650M])

    [cpu] = [one for one in products(client, "cpu") if one["name"] == "My name"]
    form = maintainer.form_values("cpu", cpu["id"])
    assert cpu["specs"]["generation"] == "Mine"
    assert form["cores"] == 4
    assert form["threads"] == 12
    assert form["cooler_included"] is False
    assert form["spec_sources"] == "https://example.com/one\nhttps://example.com/two"
    [board] = products(client, "motherboard")
    form = maintainer.form_values("motherboard", board["id"])
    assert board["name"] == "My board"
    assert form["m2_slots"] == 0
    assert form["sata_ports"] == 4
    # Filled-in specs bring their sources along, after what the maintainer wrote.
    assert form["spec_sources"] == "Box\nhttps://example.com/board"


def test_sources_are_kept_when_nothing_was_filled_in(add_products, maintainer, client):
    add_products([RYZEN_7600])
    [cpu] = products(client, "cpu")
    maintainer.edit_product(
        "cpu", cpu["id"], socket="AM5", generation="Ryzen 7000", spec_sources="Box"
    )

    add_products([RYZEN_7600])

    assert maintainer.form_values("cpu", cpu["id"])["spec_sources"] == "Box"


def test_new_cpu_generations_are_reported(add_products, maintainer, capsys):
    maintainer.add_cpu_generation("Ryzen 7000")

    add_products([RYZEN_7600, RYZEN_9700X])

    # So that a typing mistake in one is noticed.
    assert "New CPU generations: Ryzen 9000." in capsys.readouterr().out


def test_a_mistake_in_the_cpus_does_not_blame_the_motherboards(add_products):
    with pytest.raises(CommandError) as stopped:
        add_products(
            [RYZEN_7600 | {"socket": "AM6"}], [B650M | {"bios_support": "Ryzen 7000 = any"}]
        )

    assert "motherboards.csv" not in str(stopped.value)


def test_bios_support_the_maintainer_entered_is_kept(add_products, maintainer, client):
    for name in ("Ryzen 7000", "Ryzen 8000", "Ryzen 9000"):
        maintainer.add_cpu_generation(name)
    maintainer.add_product(
        "motherboard",
        name="My board",
        part_number="7D77-001R",
        bios_support=[
            ("Ryzen 7000", "Never works", ""),
            ("Ryzen 9000", "Needs a newer BIOS version", ""),
        ],
    )
    ryzen_8600g = RYZEN_7600 | {
        "name": "Ryzen 5 8600G",
        "part_number": "100-100001237BOX",
        "generation": "Ryzen 8000",
    }

    support = "Ryzen 7000 = any; Ryzen 8000 = newer 7D77v17; Ryzen 9000 = newer 7D77v1D"
    add_products([RYZEN_7600, ryzen_8600g, RYZEN_9700X], [B650M | {"bios_support": support}])

    assert bios_verdict(client, "Ryzen 5 7600", "My board") == ("incompatible", None)
    # What was missing is added: a whole generation, or only the version.
    assert bios_verdict(client, "Ryzen 5 8600G", "My board") == ("warning", "7D77v17")
    assert bios_verdict(client, "Ryzen 7 9700X", "My board") == ("warning", "7D77v1D")


def test_a_graphics_card_is_added_with_its_specs(add_products, maintainer, client):
    add_products(graphics_cards=[CARD])

    [card] = products(client, "graphics_card")
    form = maintainer.form_values("graphics_card", card["id"])
    assert (form["memory_gb"], form["length_mm"], form["power_watts"]) == (16, 229, 180)
    assert form["spec_sources"] == "https://example.com/card"
    assert card["specs"]["chipset"] == "RTX 5060 Ti"


def test_a_new_chipset_is_added_once_and_shared(add_products, client, capsys):
    white = CARD | {"name": "Dual GeForce RTX 5060 Ti White OC 16GB", "part_number": "WHITE"}

    add_products(graphics_cards=[CARD, white])

    assert [card["specs"]["chipset"] for card in products(client, "graphics_card")] == [
        "RTX 5060 Ti",
        "RTX 5060 Ti",
    ]
    assert Chipset.objects.count() == 1
    assert "New chipsets: RTX 5060 Ti." in capsys.readouterr().out


CPU_MISTAKES = [
    ({"socket": "AM6"}, "no socket “AM6”"),
    ({"cores": "six"}, "must be an integer"),
    ({"threads": "0"}, "greater than or equal to 1"),
    ({"cooler_included": "maybe"}, "not yes, no or blank"),
    ({"generation": "R" * 51}, "at most 50 characters"),
    ({"name": ""}, "cannot be blank"),
    ({"part_number": "100-100001015BOX"}, "twice"),
]
MOTHERBOARD_MISTAKES = [
    ({"form_factor": "mATX"}, "not a valid choice"),
    ({"socket": "AM6"}, "no socket “AM6”"),
    ({"bios_support": "Ryzen 700 = any"}, "no CPU generation “Ryzen 700”"),
    ({"bios_support": "Ryzen 7000 = maybe"}, "“maybe” is not"),
    ({"bios_support": "Ryzen 7000 = any 1.0"}, "“any 1.0” is not"),
    ({"bios_support": "Ryzen 7000"}, "“Ryzen 7000” is not"),
    ({"bios_support": "Ryzen 7000 = any; Ryzen 7000 = never"}, "“Ryzen 7000” twice"),
]
MEMORY_MISTAKES = [
    ({"memory_type": "DDR6"}, "not a valid choice"),
    ({"modules": "0"}, "greater than or equal to 1"),
    ({"speed_mts": "6000 MT/s"}, "must be an integer"),
]
CARD_MISTAKES = [
    ({"length_mm": "228.5"}, "must be an integer"),
    ({"chipset": "R" * 51}, "at most 50 characters"),
]


@pytest.mark.parametrize(
    ("file", "mistake", "message"),
    [("cpus.csv", *one) for one in CPU_MISTAKES]
    + [("motherboards.csv", *one) for one in MOTHERBOARD_MISTAKES]
    + [("memory.csv", *one) for one in MEMORY_MISTAKES]
    + [("graphics_cards.csv", *one) for one in CARD_MISTAKES],
)
def test_one_mistake_stops_everything(add_products, client, file, mistake, message):
    rows = {
        "cpus.csv": [RYZEN_7600],
        "motherboards.csv": [B650M | {"bios_support": ""}],
        "memory.csv": [VENGEANCE],
        "graphics_cards.csv": [CARD],
    }
    rows[file].append(rows[file][0] | {"part_number": "OTHER"} | mistake)

    with pytest.raises(CommandError, match=message) as stopped:
        add_products(*rows.values())

    assert f"{file}, line 3" in str(stopped.value)
    for category in ("cpu", "motherboard", "memory", "graphics_card"):
        assert products(client, category) == []


def test_a_mistake_leaves_existing_products_unchanged(add_products, maintainer, client):
    maintainer.add_product("cpu", part_number=RYZEN_7600["part_number"])

    with pytest.raises(CommandError, match="not a valid choice"):
        add_products([RYZEN_7600], [B650M | {"memory_type": "DDR6"}])

    [cpu] = products(client, "cpu")
    assert maintainer.form_values("cpu", cpu["id"])["cores"] == ""


def test_a_mistake_in_an_existing_product_is_reported_too(add_products):
    add_products([RYZEN_7600])

    with pytest.raises(CommandError, match="greater than or equal to 1"):
        add_products([RYZEN_7600 | {"cores": "0"}])


def test_a_part_number_of_another_category_is_refused(add_products):
    with pytest.raises(CommandError, match="twice"):
        add_products([RYZEN_7600 | {"manufacturer": "MSI", "part_number": "7D77-001R"}], [B650M])


def test_a_power_supply_is_added_with_its_wattage(add_products, client):
    add_products(
        power_supplies=[
            {
                "manufacturer": "Corsair",
                "name": "RM850x 850W Gold Fully Modular",
                "part_number": "CP-9020200",
                "capacity_watts": "850",
                "sources": "https://example.com/supply",
            }
        ]
    )

    [supply] = products(client, "power_supply")
    assert supply["specs"]["capacity_watts"] == 850


def test_a_case_is_added_with_what_fits_in_it(add_products, client):
    specs = {
        "largest_motherboard": "ATX",
        "max_cooler_height_mm": "165",
        "max_graphics_card_mm": "360",
        "max_radiator_120_mm": "360",
        "max_radiator_140_mm": "",
    }
    add_products(
        cases=[
            {
                "manufacturer": "ASUS",
                "name": "Prime AP303 Mesh Black",
                "part_number": "90DC00V0-B38000",
                "sources": "https://example.com/case",
                **specs,
            }
        ]
    )

    [case] = products(client, "case")
    assert case["specs"] == {
        "largest_motherboard": "ATX",
        "max_cooler_height_mm": 165,
        "max_graphics_card_mm": 360,
        "max_radiator_120_mm": 360,
        "max_radiator_140_mm": None,
    }


def test_coolers_are_added_with_their_sockets_and_size(add_products, client):
    add_products(coolers=[AIR_COOLER, LIQUID_COOLER])

    assert {one["part_number"]: one["specs"] for one in products(client, "cooler")} == {
        "NH-U12S redux": {
            "cooler_type": "air",
            "sockets": ["AM4", "AM5", "LGA1700"],
            "height_mm": 158,
            "radiator_mm": None,
        },
        "ACFRE00135A": {
            "cooler_type": "liquid",
            "sockets": ["AM4", "AM5", "LGA1700"],
            "height_mm": None,
            "radiator_mm": 280,
        },
    }


def test_blank_sockets_of_a_cooler_are_unknown_until_a_file_has_them(add_products, client):
    add_products(coolers=[AIR_COOLER | {"sockets": ""}])
    [cooler] = products(client, "cooler")
    assert cooler["specs"]["sockets"] is None

    add_products(coolers=[AIR_COOLER | {"sources": "https://example.com/sockets"}])
    [cooler] = products(client, "cooler")
    assert cooler["specs"]["sockets"] == ["AM4", "AM5", "LGA1700"]
    sources = Cooler.objects.get().spec_sources
    assert sources == "https://example.com/air\nhttps://example.com/sockets"


def test_sockets_that_a_cooler_already_has_are_never_changed(add_products, client, maintainer):
    maintainer.add_product(
        "cooler", manufacturer="Noctua", part_number="NH-U12S redux", sockets=["AM4"]
    )

    add_products(coolers=[AIR_COOLER])

    [cooler] = products(client, "cooler")
    assert cooler["specs"]["sockets"] == ["AM4"]
    assert cooler["specs"]["height_mm"] == 158


@pytest.mark.parametrize("sockets", ["AM4; AM6", "AM4, AM5", "AM4; AM4"])
def test_a_mistake_in_the_sockets_of_a_cooler_is_refused(add_products, client, sockets):
    with pytest.raises(CommandError, match="coolers.csv, line 2"):
        add_products(coolers=[AIR_COOLER | {"sockets": sockets}])

    assert products(client, "cooler") == []


def test_a_missing_column_is_refused(add_products):
    with pytest.raises(CommandError, match="motherboards.csv: The columns must be"):
        add_products([RYZEN_7600], leave_out="bios_support")


def test_a_missing_file_is_refused(tmp_path):
    with pytest.raises(CommandError, match="cpus.csv: It cannot be read"):
        call_command("add_products", tmp_path)


def test_a_file_that_is_not_text_is_refused(tmp_path):
    for file in FILES:
        (tmp_path / file).write_bytes(b"\xff\xfe\x00")

    with pytest.raises(CommandError, match="cpus.csv: It cannot be read"):
        call_command("add_products", tmp_path)


def test_a_listing_is_suggested_the_added_cpu(add_products, el_badr, maintainer):
    el_badr.crawl()
    [listing] = [one for one in maintainer.review_queue() if "7985WX" in one.title]
    add_products(
        [
            RYZEN_7600,
            RYZEN_7600 | {"name": "Ryzen Threadripper PRO 7985WX", "part_number": "ANOTHER"},
        ]
    )

    assert maintainer.suggestions(listing)[0] == "ANOTHER"
    assert listing in maintainer.review_queue()


def in_file(name):
    with (DATA / name).open(encoding="utf-8", newline="") as lines:
        return list(csv.DictReader(lines))


def test_the_projects_own_files_can_be_added_twice(client):
    call_command("add_products")
    call_command("add_products")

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
    call_command("add_products")

    assert bios_verdict(client, cpu, board) == verdict
