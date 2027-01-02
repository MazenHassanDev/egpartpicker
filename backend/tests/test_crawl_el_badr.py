"""Saved El Badr pages go in; Listings, price checks and failures come out in the admin."""

from collections import Counter
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from crawl.runner import SETTINGS

from .el_badr_site import (
    ASUS_B850M,
    GIGABYTE_B760M,
    HOME,
    MSI_H610M,
    RYZEN_3600,
    RYZEN_5500F,
    RYZEN_5950X,
    RYZEN_9850X3D,
    THREADRIPPER,
    by_address,
)

pytestmark = pytest.mark.django_db


def test_new_listings_are_stored(el_badr, maintainer):
    el_badr.crawl()

    listings = by_address(maintainer.listings())
    assert set(listings) == {
        THREADRIPPER,
        RYZEN_5500F,
        RYZEN_9850X3D,
        RYZEN_5950X,
        RYZEN_3600,
        MSI_H610M,
        ASUS_B850M,
        GIGABYTE_B760M,
    }
    cpu = listings[RYZEN_3600]
    assert cpu.retailer.name == "El Badr"
    assert cpu.title == "AMD RYZEN 5 3600 3.6 GHz AM4"
    assert cpu.category == "cpu"
    assert cpu.price_egp == 3500
    assert cpu.in_stock is False
    motherboard = listings[MSI_H610M]
    assert motherboard.category == "motherboard"
    assert motherboard.price_egp == 3999
    assert motherboard.in_stock is True
    assert maintainer.crawl_failures() == []


def test_a_discounted_listing_has_the_price_paid_now(el_badr, maintainer):
    el_badr.crawl()

    assert by_address(maintainer.listings())[RYZEN_9850X3D].price_egp == 26499


def test_the_one_pound_placeholder_is_not_a_price(el_badr, maintainer):
    el_badr.crawl()

    listing = by_address(maintainer.listings())[GIGABYTE_B760M]
    assert listing.price_egp is None
    assert listing.in_stock is False


def test_part_numbers_are_stored_when_the_retailer_gives_them(el_badr, maintainer):
    el_badr.crawl()

    listings = by_address(maintainer.listings())
    assert listings[THREADRIPPER].part_number == "100-100000454WOF"
    assert listings[MSI_H610M].part_number == "911-7E44-013"
    # Its page only repeats the model name.
    assert listings[ASUS_B850M].part_number == ""


def test_crawling_again_refreshes_listings_and_keeps_earlier_checks(el_badr, maintainer):
    el_badr.crawl()
    el_badr.serve_saved(
        "?path=107_33",
        "el_badr/motherboard-1.html",
        replace={"3,999EGP": "4,250EGP", ">MSI PRO H610M-S DDR4 Micro": ">MSI PRO H610M-S Micro"},
    )

    el_badr.crawl()

    listings = by_address(maintainer.listings())
    assert len(maintainer.listings()) == len(listings) == 8
    assert listings[MSI_H610M].title.startswith("MSI PRO H610M-S Micro")
    assert listings[MSI_H610M].price_egp == 4250
    assert [c.price_egp for c in maintainer.price_checks(listings[MSI_H610M])] == [4250, 3999]


def test_a_check_is_stored_even_when_nothing_changed(el_badr, maintainer):
    started = timezone.now()
    el_badr.crawl()
    el_badr.crawl()

    newer, older = maintainer.price_checks(by_address(maintainer.listings())[MSI_H610M])

    assert newer.price_egp == older.price_egp == 3999
    assert started < older.checked_at < newer.checked_at < started + timedelta(minutes=1)


def test_a_listing_is_opened_only_until_its_part_number_was_looked_for(el_badr, maintainer):
    el_badr.disconnect(MSI_H610M)
    el_badr.crawl()
    assert by_address(maintainer.listings())[MSI_H610M].price_egp == 3999
    [failure] = maintainer.crawl_failures()
    assert failure.url == HOME + MSI_H610M
    el_badr.serve_saved(MSI_H610M, "el_badr/listing-msi-h610m-s.html")

    el_badr.crawl()

    assert by_address(maintainer.listings())[MSI_H610M].part_number == "911-7E44-013"
    assert sorted(el_badr.requested) == sorted(
        ["robots.txt", "cpu", "cpu?page=2", "?path=107_33", MSI_H610M]
    )


def test_a_page_that_does_not_load_is_a_failure(el_badr, maintainer):
    el_badr.crawl()
    el_badr.serve("?path=107_33", "Bad gateway", status=502)

    el_badr.crawl()

    [failure] = maintainer.crawl_failures()
    assert failure.url == HOME + "?path=107_33"
    assert "502" in failure.reason
    listing = by_address(maintainer.listings())[MSI_H610M]
    assert listing.in_stock is True
    assert len(maintainer.price_checks(listing)) == 1


def test_a_page_without_the_expected_contents_is_a_failure(el_badr, maintainer):
    el_badr.serve_saved("?path=107_33", "el_badr/past-the-last-page.html")

    el_badr.crawl()

    [failure] = maintainer.crawl_failures()
    assert failure.url == HOME + "?path=107_33"
    assert {listing.category for listing in maintainer.listings()} == {"cpu"}


@pytest.mark.parametrize(
    ("original", "changed"),
    [
        ("3,999EGP", "Call us"),
        ("3,999EGP", "3,999USD"),
        ("3,999EGP", "1EGP"),
        ('<span class="price-normal">3,999EGP</span>', ""),
        (f"{HOME}{MSI_H610M}?path=107_33", f"{HOME}?route=product/product&product_id=8140"),
        (f"{HOME}{MSI_H610M}?", f"{HOME}index.php?route=product/product&product_id=8140&"),
        ("3,999EGP", "999,999,999,999EGP"),
    ],
)
def test_one_listing_that_cannot_be_understood_does_not_affect_the_rest(
    el_badr, maintainer, original, changed
):
    el_badr.serve_saved("?path=107_33", "el_badr/motherboard-1.html", replace={original: changed})

    el_badr.crawl()

    listings = by_address(maintainer.listings())
    assert MSI_H610M not in listings
    assert {ASUS_B850M, GIGABYTE_B760M} < set(listings)
    [failure] = maintainer.crawl_failures()
    assert "MSI PRO H610M-S" in failure.reason


@pytest.mark.parametrize("wording", ["Coming soon", "2-3 Days"])
def test_a_listing_marked_out_of_stock_is_so_whatever_the_wording(el_badr, maintainer, wording):
    el_badr.serve_saved(
        "?path=107_33", "el_badr/motherboard-1.html", replace={"Out Of Stock": wording}
    )

    el_badr.crawl()

    assert by_address(maintainer.listings())[GIGABYTE_B760M].in_stock is False


def test_unfamiliar_stock_wording_is_a_failure_and_not_out_of_stock(el_badr, maintainer):
    el_badr.serve_saved(
        "?path=107_33", "el_badr/motherboard-1.html", replace={"In Stock": "Ask in store"}
    )

    el_badr.crawl()

    assert {MSI_H610M, ASUS_B850M}.isdisjoint(by_address(maintainer.listings()))
    failures = maintainer.crawl_failures()
    assert len(failures) == 2
    assert all("Ask in store" in failure.reason for failure in failures)


def test_contradictory_stock_is_a_failure(el_badr, maintainer):
    el_badr.serve_saved(
        "?path=107_33", "el_badr/motherboard-1.html", replace={"Out Of Stock": "In Stock"}
    )

    el_badr.crawl()

    assert GIGABYTE_B760M not in by_address(maintainer.listings())
    [failure] = maintainer.crawl_failures()
    assert "GIGABYTE B760M" in failure.reason


def test_listings_missing_from_a_page_are_a_failure(el_badr, maintainer):
    """The page says how many Listings it shows, so we know when some were overlooked."""
    el_badr.serve_saved(
        "?path=107_33", "el_badr/motherboard-1.html", replace={"1 to 3 of 3": "1 to 12 of 12"}
    )

    el_badr.crawl()

    [failure] = maintainer.crawl_failures()
    assert "12" in failure.reason
    assert MSI_H610M in by_address(maintainer.listings())


def test_pages_disallowed_by_robots_txt_are_not_requested(el_badr, maintainer):
    el_badr.serve("robots.txt", "User-agent: *\nDisallow: /*?path=\n")

    el_badr.crawl()

    assert "?path=107_33" not in el_badr.requested
    assert {listing.category for listing in maintainer.listings()} == {"cpu"}
    [failure] = maintainer.crawl_failures()
    assert "robots.txt" in failure.reason


def test_the_crawl_delay_in_robots_txt_is_followed(el_badr):
    el_badr.serve("robots.txt", "User-agent: *\nCrawl-delay: 0.3\n")

    el_badr.crawl()

    assert el_badr.shortest_wait >= 0.29


def test_a_shorter_crawl_delay_does_not_speed_us_up(el_badr):
    el_badr.serve("robots.txt", "User-agent: *\nCrawl-delay: 0.01\n")

    el_badr.crawl(minimum_delay=0.3)

    assert el_badr.shortest_wait >= 0.29


def test_the_admin_screens_only_show_what_was_collected(el_badr, maintainer):
    el_badr.crawl()
    listing = maintainer.listings()[0]

    for model in ["listing", "crawlfailure"]:
        assert maintainer.browser.get(f"/admin/catalog/{model}/add/").status_code == 403
    changed = maintainer.browser.post(f"/admin/catalog/listing/{listing.pk}/change/", {})
    assert changed.status_code == 403


def test_the_command_only_accepts_a_retailer_we_can_crawl():
    with pytest.raises(Exception, match="invalid choice"):
        call_command("crawl", "unknown")


@pytest.mark.parametrize("status", [302, 403, 500, 503])
def test_nothing_is_crawled_when_robots_txt_cannot_be_read(el_badr, maintainer, status):
    el_badr.serve("robots.txt", "Server busy", status=status)

    el_badr.crawl()

    assert set(el_badr.requested) == {"robots.txt"}
    [failure] = maintainer.crawl_failures()
    assert failure.url == "https://elbadrgroupeg.store/robots.txt"
    assert str(status) in failure.reason


def test_nothing_is_crawled_when_robots_txt_does_not_load(el_badr, maintainer):
    el_badr.disconnect("robots.txt")

    el_badr.crawl()

    assert el_badr.requested == ["robots.txt"]
    [failure] = maintainer.crawl_failures()
    assert failure.url == "https://elbadrgroupeg.store/robots.txt"


def test_nothing_is_crawled_when_a_web_page_is_served_as_robots_txt(el_badr, maintainer):
    el_badr.serve("robots.txt", "\n<!DOCTYPE html><html>We will be back soon</html>")

    el_badr.crawl()

    assert el_badr.requested == ["robots.txt"]
    [failure] = maintainer.crawl_failures()
    assert failure.url == HOME + "robots.txt"


def test_a_page_that_is_not_a_web_page_is_a_failure(el_badr, maintainer):
    el_badr.serve("?path=107_33", '{"error": "maintenance"}', content_type="application/json")

    el_badr.crawl()

    [failure] = maintainer.crawl_failures()
    assert failure.url == HOME + "?path=107_33"


def test_an_older_amd_part_number_is_recognised(el_badr, maintainer):
    el_badr.serve_saved(
        RYZEN_3600,
        "el_badr/listing-threadripper-7985wx.html",
        replace={"100-100000454WOF": "YD2600BBAFBOX"},
    )

    el_badr.crawl()

    assert by_address(maintainer.listings())[RYZEN_3600].part_number == "YD2600BBAFBOX"


def test_a_cpu_model_name_is_not_a_part_number(el_badr, maintainer):
    el_badr.serve_saved(
        RYZEN_3600,
        "el_badr/listing-threadripper-7985wx.html",
        replace={"100-100000454WOF": "i7-12700KF"},
    )

    el_badr.crawl()

    assert by_address(maintainer.listings())[RYZEN_3600].part_number == ""


def test_a_busy_retailer_is_left_alone(el_badr, maintainer):
    for page in ["cpu", "?path=107_33"]:
        el_badr.serve(page, "Server busy", status=503, headers={"Retry-After": "1931"})

    el_badr.crawl()

    assert len(el_badr.requested) == 2  # robots.txt and one page
    [failure] = maintainer.crawl_failures()
    assert "503" in failure.reason


EVERY_CATEGORY = {
    "cpu": 5,
    "motherboard": 3,
    "memory": 2,
    "graphics_card": 2,
    "storage": 2,
    "power_supply": 2,
    "case": 2,
    "cooler": 2,
}


def test_every_category_reaches_the_review_queue(whole_el_badr, maintainer):
    report = whole_el_badr.crawl()

    assert report.failures == []
    assert report.successful
    waiting = Counter(listing.category for listing in maintainer.review_queue())
    assert waiting == EVERY_CATEGORY


def test_a_drive_that_only_a_subcategory_shows_is_found(whole_el_badr, maintainer):
    drive = "wd-black-sn7100-1tb-nvme-ssd-m2-2280-pcie-gen4-x4-wds100t4x0e-00cja0"
    whole_el_badr.serve_saved(
        "?path=108_34_78", "el_badr/storage-1.html", replace={drive: "only-under-ssd"}
    )
    whole_el_badr.serve_saved("only-under-ssd", "el_badr/listing-asus-b850m-plus-w.html")

    whole_el_badr.crawl()

    assert by_address(maintainer.listings())["only-under-ssd"].category == "storage"


def test_every_page_of_a_subcategory_is_read(whole_el_badr):
    whole_el_badr.serve_saved(
        "?path=108_34", "el_badr/storage-1.html", replace={"1 to 2 of 2 (1": "1 to 2 of 4 (2"}
    )
    whole_el_badr.serve_saved(
        "?path=108_34&page=2",
        "el_badr/storage-1.html",
        replace={"1 to 2 of 2 (1": "3 to 4 of 4 (2"},
    )

    assert whole_el_badr.crawl().successful
    assert "?path=108_34&page=2" in whole_el_badr.requested


def test_a_subcategory_that_cannot_be_read_fails_the_crawl(whole_el_badr):
    """Otherwise the drives that only it shows would count as missing."""
    whole_el_badr.serve("?path=108_34_76", "Bad gateway", status=502)

    assert not whole_el_badr.crawl().successful


def test_categories_of_things_we_leave_out_are_not_requested(whole_el_badr):
    whole_el_badr.crawl()

    # Laptops, monitors, accessories, bundles and external drives.
    left_out = {f"?path={number}" for number in ["61", "66", "60", "69", "108_34_77"]}
    assert left_out.isdisjoint(whole_el_badr.requested)


@pytest.mark.parametrize("page", ["cpu", MSI_H610M])
def test_a_retailer_that_forbids_a_page_is_left_alone(el_badr, maintainer, page):
    el_badr.serve(page, "Forbidden", status=403)

    el_badr.crawl()

    assert el_badr.requested[-1] == page
    [failure] = maintainer.crawl_failures()
    assert "403" in failure.reason


def test_a_crawl_stops_after_several_failed_pages_in_a_row(whole_el_badr, maintainer):
    """Such as when every page is a challenge, which a Retailer serves as if all were well."""
    for path in list(whole_el_badr.pages):
        if not path.endswith("robots.txt"):
            whole_el_badr.serve(path.removeprefix(HOME), "<html><h1>Are you human?</h1></html>")

    # Without a wait, more requests are sent before the first answers are read.
    assert not whole_el_badr.crawl(minimum_delay=0.1).successful

    # Of 11 category pages. One more may already have been on its way.
    assert len(maintainer.crawl_failures()) in (5, 6)
    assert len(whole_el_badr.requested) <= 7


def test_failed_pages_that_are_not_in_a_row_do_not_stop_a_crawl(whole_el_badr):
    for path in ["?path=18", "?path=24", "?path=57", "?path=62"]:
        whole_el_badr.serve(path, "<html><h1>Our new shop</h1></html>")

    whole_el_badr.crawl()

    assert {"?path=25", "cpu?page=2", MSI_H610M} < set(whole_el_badr.requested)


def test_a_page_of_another_category_is_a_failure(whole_el_badr, maintainer):
    whole_el_badr.serve_saved("?path=18", "el_badr/case-1.html")

    assert not whole_el_badr.crawl().successful

    [failure] = maintainer.crawl_failures()
    assert failure.url == HOME + "?path=18"
    assert "Memory" in failure.reason


def test_a_retried_category_page_still_comes_before_new_listings(el_badr):
    el_badr.serve("?path=107_33", "Gateway timeout", status=504)

    el_badr.crawl()

    tries = [n for n, path in enumerate(el_badr.requested) if path == "?path=107_33"]
    listings = [n for n, path in enumerate(el_badr.requested) if path in (THREADRIPPER, RYZEN_3600)]
    assert len(tries) == 3
    assert max(tries) < min(listings)


def test_pages_are_requested_ten_seconds_apart():
    """The maintainer chose this on #13. El Badr's robots.txt asks for at least 5."""
    assert SETTINGS["DOWNLOAD_DELAY"] == 10
    assert SETTINGS["CONCURRENT_REQUESTS"] == 1
