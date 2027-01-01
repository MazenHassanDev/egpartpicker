"""The maintainer adds many CPUs at once from a reviewed file."""

import csv

import pytest
from django.core.management import CommandError, call_command

from catalog.management.commands.add_cpus import COLUMNS, CPUS

pytestmark = pytest.mark.django_db

RYZEN_7600 = {
    "manufacturer": "AMD",
    "name": "Ryzen 5 7600",
    "part_number": "100-100001015BOX",
    "socket": "AM5",
    "cores": "6",
    "threads": "12",
    "base_clock_mhz": "3800",
    "boost_clock_mhz": "5100",
    "tdp_watts": "65",
    "integrated_graphics": "yes",
    "cooler_included": "no",
    "sources": "https://example.com/one https://example.com/two",
}


@pytest.fixture
def add_cpus(tmp_path):
    def add(*rows, columns=COLUMNS):
        file = tmp_path / "cpus.csv"
        with file.open("w", encoding="utf-8", newline="") as lines:
            writer = csv.DictWriter(lines, columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        call_command("add_cpus", file)

    return add


def cpus(client):
    return client.get("/api/products?category=cpu").json()


def test_a_cpu_is_added_with_its_specs(add_cpus, maintainer, client):
    add_cpus(RYZEN_7600)

    [cpu] = cpus(client)
    assert (cpu["manufacturer"], cpu["name"]) == ("AMD", "Ryzen 5 7600")
    form = maintainer.form_values("cpu", cpu["id"])
    assert form["cores"] == 6
    assert form["boost_clock_mhz"] == 5100
    assert form["integrated_graphics"] is True
    assert form["cooler_included"] is False
    assert form["spec_sources"] == "https://example.com/one\nhttps://example.com/two"
    assert cpu["specs"]["socket"] == "AM5"


def test_a_blank_spec_is_missing(add_cpus, maintainer, client):
    add_cpus(RYZEN_7600 | {"socket": "", "tdp_watts": "", "cooler_included": ""})

    form = maintainer.form_values("cpu", cpus(client)[0]["id"])
    assert form["socket"] == form["tdp_watts"] == form["cooler_included"] == ""


def test_an_existing_product_is_left_as_it_is(add_cpus, maintainer, client):
    maintainer.add_product("cpu", name="My name", part_number="100-100001015box", cores=4)

    add_cpus(RYZEN_7600)

    [cpu] = cpus(client)
    assert cpu["name"] == "My name"
    assert maintainer.form_values("cpu", cpu["id"])["cores"] == 4


@pytest.mark.parametrize(
    ("mistake", "message"),
    [
        ({"socket": "AM6"}, "no socket “AM6”"),
        ({"cores": "six"}, "must be an integer"),
        ({"threads": "0"}, "greater than or equal to 1"),
        ({"cooler_included": "maybe"}, "not yes, no or blank"),
        ({"name": ""}, "cannot be blank"),
        ({"part_number": "100-100001015BOX"}, "twice"),
    ],
)
def test_one_mistake_stops_everything(add_cpus, client, mistake, message):
    with pytest.raises(CommandError, match=message):
        add_cpus(RYZEN_7600, RYZEN_7600 | {"part_number": "OTHER"} | mistake)

    assert cpus(client) == []


def test_a_mistake_in_an_existing_product_is_reported_too(add_cpus):
    add_cpus(RYZEN_7600)

    with pytest.raises(CommandError, match="greater than or equal to 1"):
        add_cpus(RYZEN_7600 | {"cores": "0"})


def test_a_missing_column_is_refused(add_cpus):
    with pytest.raises(CommandError, match="The columns must be"):
        add_cpus(RYZEN_7600, columns=COLUMNS[:-1])


def test_the_projects_own_file_can_be_added_twice(client):
    with CPUS.open(encoding="utf-8", newline="") as lines:
        rows = list(csv.DictReader(lines))

    call_command("add_cpus")
    call_command("add_cpus")

    assert {cpu["part_number"] for cpu in cpus(client)} == {row["part_number"] for row in rows}
    assert all(row["sources"] for row in rows)


def test_a_listing_is_suggested_the_added_cpu(add_cpus, el_badr, maintainer):
    el_badr.crawl()
    [listing] = [one for one in maintainer.review_queue() if "7985WX" in one.title]
    add_cpus(
        RYZEN_7600,
        RYZEN_7600 | {"name": "Ryzen Threadripper PRO 7985WX", "part_number": "ANOTHER"},
    )

    assert maintainer.suggestions(listing)[0] == "ANOTHER"
    assert listing in maintainer.review_queue()
