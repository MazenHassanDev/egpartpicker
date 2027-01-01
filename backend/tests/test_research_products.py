"""The research-products skill finds out what each Listing sells, a batch at a time."""

import csv

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from catalog.management.commands.add_products import DATA, FILES
from catalog.models import Listing, PriceCheck, Retailer
from catalog.research import COLUMNS, compare, read_findings

pytestmark = pytest.mark.django_db

BOARD = {"manufacturer": "MSI", "name": "PRO B650M-A", "part_number": "7D77-002R"}
WIFI = {"manufacturer": "MSI", "name": "PRO B650M-A WIFI", "part_number": "7D77-001R"}


def new_listing(title, category="motherboard", in_stock=True, **fields):
    listing = Listing.objects.create(
        retailer=Retailer.objects.get(slug="el-badr"),
        url=f"https://example.com/{Listing.objects.count()}",
        title=title,
        category=category,
        **fields,
    )
    PriceCheck.objects.create(
        listing=listing, price_egp=100, in_stock=in_stock, checked_at=timezone.now()
    )
    return listing


def finding(listing, part_number="", reason="", **changed):
    return {
        "url": listing.url,
        "title": listing.title,
        "listing_part_number": listing.part_number,
        "manufacturer": "MSI" if part_number else "",
        "part_number": part_number,
        "reason": reason,
    } | changed


@pytest.fixture
def folder(tmp_path):
    """Writes the Products and findings of motherboards, as the skill does."""
    (tmp_path / "research").mkdir()

    def write(findings=(), products=()):
        for path, columns, rows in (
            ("research/motherboards.csv", COLUMNS, findings),
            ("motherboards.csv", FILES["motherboards.csv"].columns, products),
            ("cpus.csv", FILES["cpus.csv"].columns, ()),
            ("memory.csv", FILES["memory.csv"].columns, ()),
            ("graphics_cards.csv", FILES["graphics_cards.csv"].columns, ()),
            ("storage.csv", FILES["storage.csv"].columns, ()),
            ("power_supplies.csv", FILES["power_supplies.csv"].columns, ()),
            ("cases.csv", FILES["cases.csv"].columns, ()),
            ("coolers.csv", FILES["coolers.csv"].columns, ()),
        ):
            with (tmp_path / path).open("w", encoding="utf-8", newline="") as lines:
                writer = csv.DictWriter(lines, columns, restval="")
                writer.writeheader()
                writer.writerows(rows)
        return tmp_path

    return write


@pytest.fixture
def to_research(capsys):
    """The titles that the command gives, and the whole of what it prints."""

    def run(folder, *options):
        call_command("listings_to_research", "motherboard", *options, folder=folder)
        printed = capsys.readouterr()
        return [row["title"] for row in csv.DictReader(printed.out.splitlines())], printed.err

    return run


def test_only_unmatched_listings_in_stock_are_researched(folder, to_research, maintainer):
    new_listing("Waiting")
    new_listing("Out of stock", in_stock=False)
    new_listing("Another category", category="cpu")
    maintainer.review(new_listing("Ignored"), ignored=True)
    maintainer.add_product("motherboard", part_number="ONE")
    maintainer.review(new_listing("Matched"), product="ONE")

    assert to_research(folder())[0] == ["Waiting"]


def test_out_of_stock_listings_follow_when_asked_for(folder, to_research, settings):
    new_listing("A", in_stock=False)
    new_listing("B", in_stock=False)
    new_listing("C")
    new_listing("Gone", missed_crawls=settings.MISSED_CRAWLS_BEFORE_UNAVAILABLE, in_stock=False)

    assert to_research(folder(), "--out-of-stock")[0] == ["C", "A", "B"]
    assert to_research(folder(), "--out-of-stock", "--limit=2")[0] == ["C", "A"]


def test_finished_out_of_stock_listings_are_not_researched_again(folder, to_research):
    done = new_listing("A", in_stock=False)
    new_listing("B", in_stock=False)

    given = to_research(folder([finding(done, reason="Which version?")]), "--out-of-stock")[0]
    assert given == ["B"]


def test_finished_listings_are_not_researched_again(folder, to_research):
    sold, unclear, renamed, _ = [new_listing(title) for title in ("A", "B", "C", "D")]
    done = [
        finding(sold, "7D77-001R"),
        finding(unclear, reason="Which version?"),
        finding(renamed, "7D77-001R", title="What it was called before"),
    ]

    assert to_research(folder(done))[0] == ["C", "D"]


def test_work_is_given_in_batches(folder, to_research):
    for number in range(60):
        new_listing(f"Board {number:02}")

    first, progress = to_research(folder())
    assert len(first) == 50
    assert "60 Listings left" in progress
    assert to_research(folder(), "--limit=2")[0] == ["Board 00", "Board 01"]


def test_the_first_run_needs_no_findings_file(tmp_path, to_research):
    new_listing("Waiting")

    assert to_research(tmp_path)[0] == ["Waiting"]


def test_a_listing_that_recent_crawls_missed_is_not_in_stock(folder, to_research, settings):
    new_listing("Gone", missed_crawls=settings.MISSED_CRAWLS_BEFORE_UNAVAILABLE)

    assert to_research(folder())[0] == []


@pytest.mark.parametrize(
    ("changed", "message"),
    [
        ({"part_number": "", "manufacturer": ""}, "a Product or a reason"),
        ({"reason": "Unclear"}, "a Product or a reason"),
        ({"manufacturer": ""}, "a Product or a reason"),
        ({"part_number": "MISSING"}, "no Product"),
        ({"url": ""}, "address and title"),
    ],
)
def test_a_mistake_in_the_findings_is_reported(folder, changed, message):
    row = finding(new_listing("MSI PRO B650M-A"), BOARD["part_number"]) | changed

    with pytest.raises(CommandError, match=message):
        call_command("compare_matches", "motherboard", folder=folder([row], [BOARD]))


def test_a_listing_cannot_be_in_the_findings_twice(folder):
    row = finding(new_listing("MSI PRO B650M-A"), BOARD["part_number"])

    with pytest.raises(CommandError, match="twice"):
        call_command("compare_matches", "motherboard", folder=folder([row, row], [BOARD]))


def comparison(capsys, folder):
    call_command("compare_matches", "motherboard", folder=folder)
    return capsys.readouterr().out


def test_the_matcher_is_compared_with_the_findings(folder, capsys):
    agreed = new_listing("MSI PRO B650M-A AM5")
    wrong = new_listing("MSI PRO B650M-A WIFI AM5")
    guessed = new_listing("MSI PRO B650M-A Micro-ATX")
    nothing = new_listing("MSI B650M-A motherboard")
    findings = [
        finding(agreed, BOARD["part_number"]),
        finding(wrong, BOARD["part_number"]),
        finding(guessed, reason="It does not say which version."),
        finding(nothing, BOARD["part_number"]),
    ]

    printed = comparison(capsys, folder(findings, [BOARD, WIFI]))

    agree, rest = printed.split("## They disagree (2)")
    disagree, picked_nothing = rest.split("## The matcher picks nothing (1)")
    assert "## Both agree (1)" in agree and agreed.title in agree
    assert wrong.title in disagree and guessed.title in disagree
    assert nothing.title in picked_nothing


def test_a_wrong_part_number_cannot_hide_what_the_title_alone_would_match(folder, capsys):
    """Because an upload of the same Listing has no part number."""
    listing = new_listing("MSI PRO B650M-A WIFI", part_number="UNKNOWN")

    printed = comparison(capsys, folder([finding(listing, BOARD["part_number"])], [BOARD, WIFI]))

    assert "## They disagree (1)" in printed


def test_listings_nobody_researched_are_reported_when_they_would_be_matched(folder, capsys):
    """Turning the category on matches those out of stock too."""
    new_listing("MSI PRO B650M-A AM5", in_stock=False)
    new_listing("MSI something else", in_stock=False)

    printed = comparison(capsys, folder((), [BOARD]))

    not_researched = printed.split("## Not researched, but would be matched (1)")[1]
    assert "MSI PRO B650M-A AM5" in not_researched
    assert "something else" not in printed


def test_comparing_changes_nothing(folder, capsys, client):
    listing = new_listing("MSI PRO B650M-A AM5")

    comparison(capsys, folder([finding(listing, BOARD["part_number"])], [BOARD]))

    assert client.get("/api/products?category=motherboard").json() == []
    listing.refresh_from_db()
    assert listing.product is None


def test_the_projects_own_findings_agree_with_the_matcher():
    """So a later change to the rules or the files cannot quietly cause a wrong Match."""
    for path in sorted((DATA / "research").glob("*.csv")):
        call_command("add_products")
        result = compare(read_findings(path), FILES[path.name].model.CATEGORY)
        assert result.agree
        assert [row["title"] for row, _ in result.disagree] == []
