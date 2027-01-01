"""The maintainer uploads pages saved in a browser, and they count as if a crawl had found them."""

import re
import socket
from collections import Counter
from datetime import date, datetime, time, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from catalog.models import Retailer
from crawl.el_badr import ElBadrReader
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


def only_category(report):
    """What the report says about the category, when the files were all of one."""
    [category_report] = report.categories
    return category_report


def by_category(report):
    return {each.category: each for each in report.categories}


def test_the_pages_of_a_category_are_imported_in_any_order(maintainer):
    page_1, page_2 = whole_cpu_category()

    report = maintainer.upload(page_2, page_1)

    cpus = only_category(report)
    assert (cpus.imported, cpus.new) == (5, 5)
    assert report.problems == cpus.missing_pages == []
    assert cpus.complete
    listings = by_address(maintainer.listings())
    assert set(listings) == {THREADRIPPER, RYZEN_5500F, RYZEN_9850X3D, RYZEN_5950X, RYZEN_3600}
    assert listings[RYZEN_9850X3D].price_egp == 26499
    assert listings[RYZEN_3600].in_stock is False
    assert {listing.category for listing in listings.values()} == {"cpu"}


def test_motherboards_can_be_uploaded(maintainer):
    report = maintainer.upload(saved("motherboard-1"))

    assert only_category(report).complete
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

    report = maintainer.upload(saved(page))

    assert (only_category(report).imported, report.problems) == (2, [])
    assert only_category(report).complete
    assert {listing.category for listing in maintainer.review_queue()} == {category}
    [listing] = [found for found in maintainer.listings() if found.title.startswith(title)]
    assert listing.price_egp == price_egp
    assert listing.in_stock is True


SAVED_CATEGORIES = [
    "cpu",
    "motherboard",
    "memory",
    "graphics-card",
    "storage",
    "power-supply",
    "case",
    "cooler",
]


def test_all_categories_can_be_uploaded_together_in_any_order(maintainer):
    first_pages = [saved(f"{category}-1") for category in SAVED_CATEGORIES]

    report = maintainer.upload(saved("cpu-2"), *reversed(first_pages))

    assert report.problems == []
    found = by_category(report)
    assert set(found) == {category.replace("-", "_") for category in SAVED_CATEGORIES}
    assert all(each.complete for each in found.values())
    assert (found["cpu"].imported, found["motherboard"].imported) == (5, 3)
    stored = Counter(listing.category for listing in maintainer.listings())
    assert stored == {category: each.imported for category, each in found.items()}


def test_a_page_saved_in_chrome_reads_like_a_crawled_one(maintainer, el_badr):
    """It also shows 100 Listings, where the crawler only gets 12."""
    report = maintainer.upload(saved("cpu-saved-in-chrome"))

    cpus = only_category(report)
    assert (cpus.imported, cpus.new) == (100, 100)
    assert report.problems == []
    assert cpus.missing_pages == [2]
    assert not cpus.complete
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
    assert only_category(report).imported == 146
    assert only_category(report).complete


def test_28_pages_of_100_listings_can_be_uploaded(maintainer):
    """About as many as El Badr has in total, here as 4 pages of each of 7 categories."""
    page = (PAGES / "el_badr/cpu-saved-in-chrome.html").read_text()
    classes = list(ElBadrReader.category_classes.values())[:7]
    files = [
        SimpleUploadedFile(
            f"{category}-{number}.html",
            page.replace("category-20", category)
            .replace(f"{HOME}cpu/", f"{HOME}{category}/{category}-{number}-")
            .replace(
                "1 to 100 of 146 (2 Pages)",
                f"{number * 100 + 1} to {number * 100 + 100} of 400 (4 Pages)",
            )
            .encode(),
        )
        for category in classes
        for number in range(4)
    ]

    report = maintainer.upload(*files)

    assert report.problems == []
    assert [(each.imported, each.complete) for each in report.categories] == [(400, True)] * 7


SUBCATEGORIES = {"Hard": 34, "SSD": 78, "Internal": 76, "External": 77}


def subcategory(name, replace=None):
    """A page of one of El Badr's storage subcategories, which has the same Listings."""
    number = f"category-{SUBCATEGORIES[name]}"
    return saved("storage-1", f"{name}.html", {"category-108": number} | (replace or {}))


def whole_storage_category(replace=None):
    return [
        saved("storage-1", replace=replace),
        *(subcategory(name, replace) for name in SUBCATEGORIES),
    ]


def without_ironwolf():
    """What to replace, so that a storage page has another Listing instead of it."""
    text = (PAGES / "el_badr/storage-1.html").read_text()
    [address] = set(re.findall(rf"{HOME}([\w-]*ironwolf[\w-]*)", text))
    return {address: "another-drive"}


@pytest.mark.parametrize("name", SUBCATEGORIES)
def test_a_storage_subcategory_can_be_uploaded(maintainer, name):
    report = maintainer.upload(subcategory(name))

    assert report.problems == []
    assert only_category(report).name == f"Storage ({name})"
    assert only_category(report).imported == 2
    assert {listing.category for listing in maintainer.listings()} == {"storage"}


def test_the_same_page_number_of_each_storage_part_can_be_uploaded_together(maintainer):
    """A drive in several of them is stored, and counted as new, once."""
    report = maintainer.upload(*reversed(whole_storage_category()))

    assert report.problems == []
    assert [each.part for each in report.categories] == ["", *SUBCATEGORIES]
    assert [each.new for each in report.categories] == [2, 0, 0, 0, 0]
    assert all(each.complete and not each.incomplete_parts for each in report.categories)
    listings = maintainer.listings()
    assert len(listings) == 2
    assert all(len(maintainer.price_checks(listing)) == 1 for listing in listings)


def test_a_drive_is_missing_only_when_every_part_of_storage_lacks_it(maintainer):
    maintainer.upload(*whole_storage_category(), saved_on=LAST_WEEK)
    gone = without_ironwolf()

    # Some parts are not uploaded.
    some = maintainer.upload(
        saved("storage-1", replace=gone),
        subcategory("SSD", gone),
        saved_on=TODAY - timedelta(days=3),
    )
    assert all(each.complete for each in some.categories)
    assert some.categories[0].incomplete_parts == [
        "Storage (Hard)",
        "Storage (Internal)",
        "Storage (External)",
    ]
    assert missed(maintainer) == {}

    # One part still has it.
    *others, _ = whole_storage_category(gone)
    maintainer.upload(*others, subcategory("External"), saved_on=TODAY - timedelta(days=2))
    assert missed(maintainer) == {}

    maintainer.upload(*whole_storage_category(gone))
    assert list(missed(maintainer).values()) == [1]


def test_the_screen_names_the_parts_of_storage_that_are_needed(maintainer):
    shown = shown_after(maintainer, subcategory("Hard"))

    assert "Storage (Hard) Listings imported: 2" in shown
    assert "That also needs every page of: Storage, Storage (SSD)" in shown
    assert "count as missing" not in shown


def shown_after(maintainer, *files):
    """The text of the screen after an upload."""
    response = maintainer.submit_upload(*files)
    return " ".join(re.sub(r"<[^>]+>", "", response.content.decode()).split())


def test_the_screen_shows_the_result_of_each_category(maintainer):
    shown = shown_after(
        maintainer, saved("cpu-2"), saved("motherboard-1"), saved("listing-msi-h610m-s")
    )

    assert "listing-msi-h610m-s.html: It is not a page of a category" in shown
    cpus, motherboards = shown.split("CPU Listings imported:")[1].split("Motherboard Listings")
    assert cpus.startswith(" 2, of which new: 2.")
    assert "Missing pages, of 2 with 3 Listings each: 1." in cpus
    assert "no Listing was counted as missing" in cpus
    assert motherboards.startswith(" imported: 3, of which new: 3.")
    assert "The whole category was read" in motherboards


def test_the_screen_explains_why_a_category_without_missing_pages_is_partial(maintainer):
    unexplained = "the pages do not add up to the whole category"

    assert unexplained in shown_after(maintainer, *changed_while_saving(), saved("memory-1"))
    assert unexplained not in shown_after(maintainer, *unreadable_listing())


def test_the_screen_says_when_no_file_could_be_used(maintainer):
    shown = shown_after(maintainer, saved("listing-msi-h610m-s"))

    assert "No file could be used, so nothing was imported." in shown


def test_the_listings_screen_links_to_the_upload(maintainer):
    assert f'href="{UPLOAD}"' in maintainer.browser.get("/admin/catalog/listing/").content.decode()
    form = maintainer.browser.get(UPLOAD).context["form"]
    assert form["saved_on"].value() == TODAY


def test_only_a_logged_in_maintainer_can_upload(maintainer, client):
    fields = {"retailer": "el-badr", "saved_on": TODAY, "files": saved("cpu-1")}
    assert "/login/" in client.post(UPLOAD, fields).url
    helper = get_user_model().objects.create_user("helper", password="secret", is_staff=True)
    client.force_login(helper)
    assert client.post(UPLOAD, fields).status_code == 403
    assert maintainer.listings() == []


@pytest.mark.parametrize("retailer", ["", "unknown", "without-a-reader"])
def test_only_retailers_with_a_page_reader_can_be_chosen(maintainer, retailer):
    Retailer.objects.create(name="Other", slug="without-a-reader", website="https://other.example")

    response = maintainer.submit_upload(saved("cpu-1"), retailer=retailer)

    assert "retailer" in response.context["form"].errors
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
    maintainer.upload(saved("motherboard-1"))

    assert len(maintainer.review_queue()) == 3
    assert offers(client) == {"RIGHT": []}

    maintainer.review(by_address(maintainer.listings())[MSI_H610M], product="RIGHT")

    [offer] = offers(client)["RIGHT"]
    assert offer["price_egp"] == "3999.00"
    assert datetime.fromisoformat(offer["checked_at"]) == start_of(TODAY)


@pytest.mark.parametrize(("days_ago", "is_old"), [(6, False), (8, True)])
def test_an_uploaded_price_gets_old_like_any_other(maintainer, client, days_ago, is_old):
    maintainer.add_product("motherboard", part_number="RIGHT")
    maintainer.upload(saved("motherboard-1"), saved_on=TODAY - timedelta(days=days_ago))
    maintainer.review(by_address(maintainer.listings())[MSI_H610M], product="RIGHT")

    [offer] = offers(client)["RIGHT"]

    assert offer["price_is_old"] is is_old


@pytest.mark.parametrize("newer", ["crawl", "upload"])
def test_older_pages_never_replace_what_is_newer(el_badr, maintainer, client, newer):
    maintainer.add_product("motherboard", part_number="RIGHT")
    if newer == "crawl":
        el_badr.crawl()
    else:
        maintainer.upload(saved("motherboard-1"))
    maintainer.review(by_address(maintainer.listings())[MSI_H610M], product="RIGHT")
    [before] = offers(client)["RIGHT"]
    older = saved(
        "motherboard-1", replace={"3,999EGP": "3,500EGP", ">MSI PRO H610M-S DDR4": ">Old title"}
    )

    report = maintainer.upload(older, saved_on=LAST_WEEK)

    assert (only_category(report).imported, only_category(report).new) == (3, 0)
    assert offers(client)["RIGHT"] == [before]
    listing = by_address(maintainer.listings())[MSI_H610M]
    assert listing.title.startswith("MSI PRO H610M-S DDR4")
    assert [check.price_egp for check in maintainer.price_checks(listing)] == [3999, 3500]


def test_newer_pages_replace_an_older_price(maintainer):
    maintainer.upload(saved("motherboard-1"), saved_on=LAST_WEEK)
    newer = saved("motherboard-1", replace={"3,999EGP": "4,250EGP"})

    maintainer.upload(newer)

    assert by_address(maintainer.listings())[MSI_H610M].price_egp == 4250


def test_files_that_cannot_be_used_are_named_and_the_others_imported(maintainer):
    report = maintainer.upload(
        SimpleUploadedFile("empty.html", b""),
        SimpleUploadedFile("photo.html", bytes(range(256)) * 50),
        saved("past-the-last-page"),
        saved("cpu-1", name="laptops.html", replace={"category-20": "category-999"}),
        saved("cpu-1", name="filtered.html", replace=FILTERED[0]),
        saved("cpu-1"),
        saved("motherboard-1"),
        saved("cpu-1", name="cpu-1 (1).html"),
        saved("cpu-2"),
    )

    assert set(reasons(report)) == {
        "empty.html",
        "photo.html",
        "past-the-last-page.html",
        "laptops.html",
        "filtered.html",
        "cpu-1 (1).html",
    }
    assert "not a page of a category" in reasons(report)["laptops.html"]
    assert "cpu-1.html" in reasons(report)["cpu-1 (1).html"]
    found = by_category(report)
    assert {category: each.imported for category, each in found.items()} == {
        "cpu": 5,
        "motherboard": 3,
    }
    # None of the others was needed.
    assert all(each.complete for each in found.values())


def test_a_listing_that_cannot_be_read_is_reported_with_its_file(maintainer):
    page = saved("motherboard-1", replace={"3,999EGP": "Call us"})

    report = maintainer.upload(page)

    assert only_category(report).imported == 2
    assert "MSI PRO H610M-S" in reasons(report)["motherboard-1.html"]
    assert not only_category(report).complete


def test_a_listing_that_cannot_be_stored_does_not_stop_the_others(maintainer):
    page = saved("motherboard-1", replace={"3,999EGP": "999,999,999,999EGP"})

    report = maintainer.upload(page)

    assert only_category(report).imported == 2
    assert "MSI PRO H610M-S" in reasons(report)["motherboard-1.html"]
    assert not only_category(report).complete


FILTERED = [
    {"</body>": f'<ul class="pagination"><a href="{HOME}cpu?fq=1&amp;page=2">2</a></ul></body>'},
    {"</body>": '<div class="module-filter"><input type="radio" name="q" checked></div></body>'},
]


@pytest.mark.parametrize("replace", FILTERED)
def test_a_filtered_page_cannot_be_used(maintainer, replace):
    """It would make every other Listing look missing."""
    report = maintainer.upload(saved("cpu-1", replace=replace))

    assert "filtered" in reasons(report)["cpu-1.html"]
    assert report.categories == []
    assert maintainer.listings() == []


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
    maintainer.upload(saved("motherboard-1"), saved_on=LAST_WEEK)


def test_a_complete_upload_counts_missing_listings_of_its_category_only(all_crawled, maintainer):
    assert only_category(maintainer.upload(*without_ryzen_3600())).complete

    assert missed(maintainer) == {RYZEN_3600: 1}


def test_each_category_is_judged_complete_by_itself(all_crawled, maintainer):
    """CPUs are complete without one of them. Motherboards lack one too, but also a page."""
    without_msi_and_a_page = {
        f"/{MSI_H610M}": "/another",
        "1 to 3 of 3 (1 Pages)": "1 to 3 of 6 (2 Pages)",
    }
    motherboards = saved("motherboard-1", replace=without_msi_and_a_page)

    report = maintainer.upload(motherboards, *without_ryzen_3600())

    found = by_category(report)
    assert found["cpu"].complete
    assert (found["cpu"].new, found["cpu"].missing_pages) == (0, [])
    assert not found["motherboard"].complete
    assert (found["motherboard"].new, found["motherboard"].missing_pages) == (1, [2])
    assert missed(maintainer) == {RYZEN_3600: 1}


def test_a_listing_in_two_categories_is_new_only_once(maintainer):
    motherboards = saved("motherboard-1", replace={f"/{MSI_H610M}": f"/{RYZEN_3600}"})

    found = by_category(maintainer.upload(motherboards, *whole_cpu_category()))

    assert (found["cpu"].imported, found["cpu"].new) == (5, 5)
    assert (found["motherboard"].imported, found["motherboard"].new) == (3, 2)
    assert len(maintainer.listings()) == 7


@pytest.mark.parametrize("motherboards_first", [True, False])
def test_a_listing_that_moved_to_another_category_is_not_missing(
    all_crawled, maintainer, motherboards_first
):
    """Its old category is complete without it, but the same upload found it in the other one."""
    motherboards = saved("motherboard-1", replace={f"/{MSI_H610M}": f"/{RYZEN_3600}"})
    cpus = without_ryzen_3600()
    files = (motherboards, *cpus) if motherboards_first else (*cpus, motherboards)

    report = maintainer.upload(*files)

    assert all(each.complete for each in report.categories)
    moved = by_address(maintainer.listings())[RYZEN_3600]
    assert (moved.category, moved.missed_at) == ("motherboard", None)
    assert missed(maintainer) == {MSI_H610M: 1}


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

    assert (only_category(report).imported, only_category(report).new) == (4, 0)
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
    assert not only_category(maintainer.upload(*files())).complete

    assert missed(maintainer) == {}


def test_older_pages_do_not_count_a_listing_found_since_as_missing(el_badr, maintainer):
    el_badr.crawl()

    assert only_category(maintainer.upload(*without_ryzen_3600(), saved_on=LAST_WEEK)).complete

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

    assert only_category(maintainer.upload(*whole_cpu_category())).complete


def test_the_uploaded_files_are_not_kept(maintainer, settings, tmp_path):
    settings.FILE_UPLOAD_TEMP_DIR = str(tmp_path)
    settings.MEDIA_ROOT = str(tmp_path)
    settings.FILE_UPLOAD_MAX_MEMORY_SIZE = 0  # So that Django writes them to disk.

    assert only_category(maintainer.upload(*whole_cpu_category())).complete

    assert list(tmp_path.iterdir()) == []


def test_uploads_work_without_a_crawler(maintainer, monkeypatch):
    monkeypatch.delitem(SPIDERS, "el-badr")

    assert only_category(maintainer.upload(*whole_cpu_category())).complete
