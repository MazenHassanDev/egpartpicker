"""Matches that were checked by hand are reviewed in a file, then made together."""

import csv

import pytest
from django.core.management import CommandError, call_command

from catalog.management.commands.match_by_hand import COLUMNS
from catalog.models import Listing, Motherboard, Retailer

pytestmark = pytest.mark.django_db


@pytest.fixture
def board():
    return Motherboard.objects.create(
        manufacturer="MSI", name="B450M PRO-VDH MAX", part_number="7A38-043R"
    )


@pytest.fixture
def listing():
    return Listing.objects.create(
        retailer=Retailer.objects.get(slug="el-badr"),
        url="https://example.com/b450m",
        title="MSI B450M PRO-VDH AM4 AMD MAX",
        category="motherboard",
    )


@pytest.fixture
def match(tmp_path, capsys):
    def run(*rows):
        path = tmp_path / "matched_by_hand.csv"
        with path.open("w", encoding="utf-8", newline="") as lines:
            writer = csv.DictWriter(lines, COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        call_command("match_by_hand", path)
        return capsys.readouterr().out

    return run


def row(**changed):
    return {
        "url": "https://example.com/b450m",
        "title": "MSI B450M PRO-VDH AM4 AMD MAX",
        "listing_part_number": "",
        "manufacturer": "MSI",
        "part_number": "7A38-043R",
        "checked": "The name.",
    } | changed


def test_a_match_counts_as_the_maintainers_decision(board, listing, match):
    assert "Matched 1 Listings, skipped 0." in match(row())

    listing.refresh_from_db()
    assert listing.product_id == board.pk
    decision = listing.decisions.get()
    assert decision.decision == "matched"
    assert [one["part_number"] for one in decision.suggestions] == ["7A38-043R"]


def test_a_listing_somebody_decided_about_is_left_alone(board, listing, match):
    match(row())
    listing.decide(suggestions=[])  # Returned to the queue.

    assert "already been decided about" in match(row())
    listing.refresh_from_db()
    assert listing.product is None
    assert listing.decisions.count() == 2


@pytest.mark.parametrize("changed", [{"title": "Another"}, {"listing_part_number": "7A38-044R"}])
def test_a_listing_that_has_changed_is_left_alone(board, listing, match, changed):
    assert "has changed since" in match(row(**changed))
    assert not listing.decisions.exists()


def test_a_listing_that_is_not_there_is_reported(board, match):
    assert "there is no such Listing" in match(row())


@pytest.mark.parametrize(
    ("wrong", "message"),
    [
        ({"url": "https://example.com/2", "part_number": "NONE"}, "no Product NONE"),
        ({"url": "https://example.com/2", "checked": ""}, "can be blank"),
        ({}, "in the file twice"),
    ],
)
def test_a_mistake_means_nothing_is_matched(board, listing, match, wrong, message):
    with pytest.raises(CommandError, match=message):
        match(row(), row(**wrong))
    assert not listing.decisions.exists()


def test_a_product_of_another_category_is_a_mistake(board, listing, match):
    Listing.objects.update(category="case")
    with pytest.raises(CommandError, match="another category"):
        match(row())


def test_the_projects_own_file_names_known_products():
    call_command("add_products")
    call_command("match_by_hand")
