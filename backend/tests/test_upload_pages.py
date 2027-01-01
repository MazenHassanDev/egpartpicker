"""The maintainer uploads pages saved in a browser, and they count as if a crawl had found them."""

import re
import socket
from datetime import date, datetime, time, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from crawl.runner import SPIDERS

from .el_badr_site import (
    HOME,
    MSI_H610M,
    RYZEN_3600,
    RYZEN_5500F,
    RYZEN_5950X,
    RYZEN_9850X3D,
    THREADRIPPER,
    by_address,
)
from .public_api import offers
from .retailer_site import PAGES

pytestmark = pytest.mark.django_db

UPLOAD = "/admin/catalog/listing/upload/"
MOTHERBOARDS = "el-badr/motherboard"
PAGINATION = '<div class="row pagination-results">'
TODAY = timezone.localdate()
LAST_WEEK = TODAY - timedelta(days=7)


def saved(page, name=None, replace=None):
    """A saved El Badr page, as the browser sends it."""
    text = (PAGES / f"el_badr/{page}.html").read_text()
    for old, new in (replace or {}).items():
        assert old in text, f"{old!r} is not in {page}"
        text = text.replace(old, new)
    return SimpleUploadedFile(name or f"{page}.html", text.encode(), "text/html")


def whole_cpu_category():
    return saved("cpu-1"), saved("cpu-2")


def without_ryzen_3600():
    """The CPU category after El Badr stopped selling its last CPU."""
    text = (PAGES / "el_badr/cpu-2.html").read_text()
    # Its card is the last one.
    gone = text[text.rindex('<div class="product-layout ') : text.index(PAGINATION)]
    return (
        saved("cpu-1", replace={"1 to 3 of 5": "1 to 3 of 4"}),
        saved("cpu-2", replace={gone: "</div>", "4 to 5 of 5": "4 to 4 of 4"}),
    )


def start_of(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def reasons(report):
    return dict(report.problems)


def test_the_pages_of_a_category_are_imported_in_any_order(maintainer):
    page_1, page_2 = whole_cpu_category()

    report = maintainer.upload(page_2, page_1)

    assert (report.imported, report.new) == (5, 5)
    assert report.problems == report.missing_pages == []
    assert report.complete
    listings = by_address(maintainer.listings())
    assert set(listings) == {THREADRIPPER, RYZEN_5500F, RYZEN_9850X3D, RYZEN_5950X, RYZEN_3600}
    assert listings[RYZEN_9850X3D].price_egp == 26499
    assert listings[RYZEN_3600].in_stock is False
    assert {listing.category for listing in listings.values()} == {"cpu"}


def test_motherboards_can_be_uploaded(maintainer):
    report = maintainer.upload(saved("motherboard-1"), category=MOTHERBOARDS)

    assert report.complete
    assert by_address(maintainer.listings())[MSI_H610M].category == "motherboard"


@pytest.mark.parametrize(
    ("category", "title", "price_egp"),
    [
        ("memory", "XPG Lancer Blade RGB", 34999),
        ("graphics_card", "MSI GeForce RTX", 19499),
        ("storage", "Seagate IronWolf 10TB", 34999),
        ("power_supply", "ASUS Pro WS", 24499),
        ("case", "ASUS Prime AP303 TG", 5650),
        ("cooler", "ASUS ROG Ryuo", 21299),
    ],
)
def test_categories_that_are_not_crawled_can_be_uploaded(maintainer, category, title, price_egp):
    page = f"{category.replace('_', '-')}-1"

    report = maintainer.upload(saved(page), category=f"el-badr/{category}")

    assert (report.imported, report.problems) == (2, [])
    assert report.complete
    assert {listing.category for listing in maintainer.review_queue()} == {category}
    [listing] = [found for found in maintainer.listings() if found.title.startswith(title)]
    assert listing.price_egp == price_egp
    assert listing.in_stock is True


def test_a_page_saved_in_chrome_reads_like_a_crawled_one(maintainer, el_badr):
    """It also shows 100 Listings, where the crawler only gets 12."""
    report = maintainer.upload(saved("cpu-saved-in-chrome"))

    assert (report.imported, report.new) == (100, 100)
    assert report.problems == []
    assert report.missing_pages == [2]
    assert not report.complete
    uploaded = by_address(maintainer.listings())[THREADRIPPER]
    el_badr.crawl()
    crawled = by_address(maintainer.listings())[THREADRIPPER]
    assert (uploaded.title, uploaded.price_egp) == (crawled.title, crawled.price_egp)


def test_larger_pages_can_make_up_a_whole_category(maintainer):
    page = (PAGES / "el_badr/cpu-saved-in-chrome.html").read_text()
    # Before that, the sidebar advertises other Listings.
    start = page.index('<div class="product-layout ', page.index('<div class="main-products '))
    cards = re.split(r'(?=<div class="product-layout )', page[start : page.index(PAGINATION)])[1:]
    end = page[page.index(PAGINATION) :]
    others = [card.replace(f"{HOME}cpu/", f"{HOME}cpu/other-") for card in cards[:46]]
    text = "".join([page[:start], *others, "</div>", end]).replace(
        "1 to 100 of 146", "101 to 146 of 146"
    )
    page_2 = SimpleUploadedFile("page-2.html", text.encode())

    report = maintainer.upload(page_2, saved("cpu-saved-in-chrome"))

    assert report.problems == []
    assert report.imported == 146
    assert report.complete


def test_the_screen_shows_the_result(maintainer):
    response = maintainer.submit_upload(saved("cpu-2"), saved("motherboard-1"))

    shown = " ".join(re.sub(r"<[^>]+>", "", response.content.decode()).split())
    assert "Listings imported: 2, of which new: 2." in shown
    assert "motherboard-1.html: It is not a page of the CPU category." in shown
    assert "Missing pages, of 2 with 3 Listings each: 1." in shown
    assert "no Listing was counted as missing" in shown


def test_the_listings_screen_links_to_the_upload(maintainer):
    assert f'href="{UPLOAD}"' in maintainer.browser.get("/admin/catalog/listing/").content.decode()
    form = maintainer.browser.get(UPLOAD).context["form"]
    assert form["saved_on"].value() == TODAY


def test_only_a_logged_in_maintainer_can_upload(maintainer, client):
    fields = {"category": "el-badr/cpu", "saved_on": TODAY, "files": saved("cpu-1")}
    assert "/login/" in client.post(UPLOAD, fields).url
    helper = get_user_model().objects.create_user("helper", password="secret", is_staff=True)
    client.force_login(helper)
    assert client.post(UPLOAD, fields).status_code == 403
    assert maintainer.listings() == []


@pytest.mark.parametrize("category", ["", "el-badr/laptop", "unknown/cpu", "el-badr"])
def test_only_categories_with_a_page_reader_can_be_chosen(maintainer, category):
    response = maintainer.submit_upload(saved("cpu-1"), category=category)

    assert "category" in response.context["form"].errors
    assert maintainer.listings() == []


def test_a_date_in_the_future_is_refused(maintainer):
    response = maintainer.submit_upload(saved("cpu-1"), saved_on=TODAY + timedelta(days=1))

    assert "saved_on" in response.context["form"].errors
    assert maintainer.listings() == []


def test_price_checks_carry_the_date_the_pages_were_saved(maintainer):
    maintainer.upload(*whole_cpu_category(), saved_on=date(2026, 12, 25))

    for listing in maintainer.listings():
        [check] = maintainer.price_checks(listing)
        assert timezone.localdate(check.checked_at) == date(2026, 12, 25)


def test_only_approved_matches_produce_offers(maintainer, client):
    maintainer.add_product("motherboard", part_number="RIGHT")
    maintainer.upload(saved("motherboard-1"), category=MOTHERBOARDS)

    assert len(maintainer.review_queue()) == 3
    assert offers(client) == {"RIGHT": []}

    maintainer.review(by_address(maintainer.listings())[MSI_H610M], product="RIGHT")

    [offer] = offers(client)["RIGHT"]
    assert offer["price_egp"] == "3999.00"
    assert datetime.fromisoformat(offer["checked_at"]) == start_of(TODAY)


@pytest.mark.parametrize(("days_ago", "is_old"), [(6, False), (8, True)])
def test_an_uploaded_price_gets_old_like_any_other(maintainer, client, days_ago, is_old):
    maintainer.add_product("motherboard", part_number="RIGHT")
    maintainer.upload(
        saved("motherboard-1"), category=MOTHERBOARDS, saved_on=TODAY - timedelta(days=days_ago)
    )
    maintainer.review(by_address(maintainer.listings())[MSI_H610M], product="RIGHT")

    [offer] = offers(client)["RIGHT"]

    assert offer["price_is_old"] is is_old


@pytest.mark.parametrize("newer", ["crawl", "upload"])
def test_older_pages_never_replace_what_is_newer(el_badr, maintainer, client, newer):
    maintainer.add_product("motherboard", part_number="RIGHT")
    if newer == "crawl":
        el_badr.crawl()
    else:
        maintainer.upload(saved("motherboard-1"), category=MOTHERBOARDS)
    maintainer.review(by_address(maintainer.listings())[MSI_H610M], product="RIGHT")
    [before] = offers(client)["RIGHT"]
    older = saved(
        "motherboard-1", replace={"3,999EGP": "3,500EGP", ">MSI PRO H610M-S DDR4": ">Old title"}
    )

    report = maintainer.upload(older, category=MOTHERBOARDS, saved_on=LAST_WEEK)

    assert report.imported == 3
    assert report.new == 0
    assert offers(client)["RIGHT"] == [before]
    listing = by_address(maintainer.listings())[MSI_H610M]
    assert listing.title.startswith("MSI PRO H610M-S DDR4")
    assert [check.price_egp for check in maintainer.price_checks(listing)] == [3999, 3500]


def test_newer_pages_replace_an_older_price(maintainer):
    maintainer.upload(saved("motherboard-1"), category=MOTHERBOARDS, saved_on=LAST_WEEK)
    newer = saved("motherboard-1", replace={"3,999EGP": "4,250EGP"})

    maintainer.upload(newer, category=MOTHERBOARDS)

    assert by_address(maintainer.listings())[MSI_H610M].price_egp == 4250


def test_files_that_cannot_be_used_are_named_and_the_others_imported(maintainer):
    report = maintainer.upload(
        SimpleUploadedFile("empty.html", b""),
        SimpleUploadedFile("photo.html", bytes(range(256)) * 50),
        saved("past-the-last-page"),
        saved("motherboard-1"),
        saved("cpu-1"),
        saved("cpu-1", name="cpu-1 (1).html"),
        saved("cpu-2"),
    )

    assert report.imported == 5
    assert set(reasons(report)) == {
        "empty.html",
        "photo.html",
        "past-the-last-page.html",
        "motherboard-1.html",
        "cpu-1 (1).html",
    }
    assert "CPU" in reasons(report)["motherboard-1.html"]
    assert "cpu-1.html" in reasons(report)["cpu-1 (1).html"]
    # None of them was needed.
    assert report.complete


def test_a_listing_that_cannot_be_read_is_reported_with_its_file(maintainer):
    page = saved("motherboard-1", replace={"3,999EGP": "Call us"})

    report = maintainer.upload(page, category=MOTHERBOARDS)

    assert report.imported == 2
    assert "MSI PRO H610M-S" in reasons(report)["motherboard-1.html"]
    assert not report.complete


def test_a_listing_that_cannot_be_stored_does_not_stop_the_others(maintainer):
    page = saved("motherboard-1", replace={"3,999EGP": "999,999,999,999EGP"})

    report = maintainer.upload(page, category=MOTHERBOARDS)

    assert report.imported == 2
    assert "MSI PRO H610M-S" in reasons(report)["motherboard-1.html"]
    assert not report.complete


FILTERED = [
    {"</body>": f'<ul class="pagination"><a href="{HOME}cpu?fq=1&amp;page=2">2</a></ul></body>'},
    {"</body>": '<div class="module-filter"><input type="radio" name="q" checked></div></body>'},
]


@pytest.mark.parametrize("replace", FILTERED)
def test_a_filtered_page_cannot_be_used(maintainer, replace):
    """It would make every other Listing look missing."""
    report = maintainer.upload(saved("cpu-1", replace=replace))

    assert "filtered" in reasons(report)["cpu-1.html"]
    assert report.imported == 0


def missed(maintainer):
    return {
        address: listing.missed_crawls
        for address, listing in by_address(maintainer.listings()).items()
        if listing.missed_crawls
    }


@pytest.fixture
def all_crawled(el_badr, maintainer):
    """CPUs and motherboards, last seen a week ago."""
    maintainer.upload(*whole_cpu_category(), saved_on=LAST_WEEK)
    maintainer.upload(saved("motherboard-1"), category=MOTHERBOARDS, saved_on=LAST_WEEK)


def test_a_complete_upload_counts_missing_listings_of_its_category_only(all_crawled, maintainer):
    assert maintainer.upload(*without_ryzen_3600()).complete

    assert missed(maintainer) == {RYZEN_3600: 1}


def test_an_offer_becomes_unavailable_after_enough_complete_uploads(
    all_crawled, maintainer, client, settings
):
    settings.MISSED_CRAWLS_BEFORE_UNAVAILABLE = 2
    maintainer.add_product("cpu", part_number="RIGHT")
    maintainer.review(by_address(maintainer.listings())[RYZEN_3600], product="RIGHT")

    maintainer.upload(*without_ryzen_3600(), saved_on=TODAY - timedelta(days=1))
    assert offers(client, "cpu")["RIGHT"][0]["available"] is True
    maintainer.upload(*without_ryzen_3600())
    assert offers(client, "cpu")["RIGHT"][0]["available"] is False

    maintainer.upload(*whole_cpu_category())
    assert offers(client, "cpu")["RIGHT"][0]["available"] is True


def test_uploading_the_same_pages_again_changes_nothing(all_crawled, maintainer):
    maintainer.upload(*without_ryzen_3600())

    report = maintainer.upload(*without_ryzen_3600())

    assert (report.imported, report.new) == (4, 0)
    assert missed(maintainer) == {RYZEN_3600: 1}
    assert len(maintainer.price_checks(by_address(maintainer.listings())[THREADRIPPER])) == 2


def unreadable_listing():
    page_1, page_2 = without_ryzen_3600()
    text = page_1.read().decode().replace("480,000EGP", "Call us")
    return SimpleUploadedFile("cpu-1.html", text.encode()), page_2


def changed_while_saving():
    """One more Listing in total by the time the second page was saved."""
    return saved("cpu-1", replace={"1 to 3 of 5": "1 to 3 of 4"}), saved("cpu-2")


def sorted_differently():
    """The second page repeats a Listing of the first, so another one was never seen."""
    page_1, page_2 = without_ryzen_3600()
    text = page_2.read().decode().replace(f"/{RYZEN_5950X}", f"/{THREADRIPPER}")
    return page_1, SimpleUploadedFile("cpu-2.html", text.encode())


@pytest.mark.parametrize(
    "files",
    [
        lambda: without_ryzen_3600()[:1],
        unreadable_listing,
        changed_while_saving,
        sorted_differently,
    ],
    ids=["partial", "unreadable_listing", "changed_while_saving", "sorted_differently"],
)
def test_an_incomplete_upload_never_counts_a_listing_as_missing(all_crawled, maintainer, files):
    assert not maintainer.upload(*files()).complete

    assert missed(maintainer) == {}


def test_older_pages_do_not_count_a_listing_found_since_as_missing(el_badr, maintainer):
    el_badr.crawl()

    assert maintainer.upload(*without_ryzen_3600(), saved_on=LAST_WEEK).complete

    assert missed(maintainer) == {}


def test_older_pages_do_not_bring_back_a_listing_missed_since(all_crawled, maintainer):
    maintainer.upload(*without_ryzen_3600())

    maintainer.upload(*whole_cpu_category(), saved_on=TODAY - timedelta(days=2))

    assert missed(maintainer) == {RYZEN_3600: 1}


def test_the_upload_never_contacts_the_retailer(maintainer, monkeypatch):
    def refuse(*args):
        raise AssertionError("The upload opened a connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)

    assert maintainer.upload(*whole_cpu_category()).complete


def test_the_uploaded_files_are_not_kept(maintainer, settings, tmp_path):
    settings.FILE_UPLOAD_TEMP_DIR = str(tmp_path)
    settings.MEDIA_ROOT = str(tmp_path)
    settings.FILE_UPLOAD_MAX_MEMORY_SIZE = 0  # So that Django writes them to disk.

    assert maintainer.upload(*whole_cpu_category()).complete

    assert list(tmp_path.iterdir()) == []


def test_uploads_work_without_a_crawler(maintainer, monkeypatch):
    monkeypatch.delitem(SPIDERS, "el-badr")

    assert maintainer.upload(*whole_cpu_category()).complete
