"""Saved El Badr pages go in; Listings, price checks and failures come out in the admin."""

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from .retailer_site import RetailerSite

pytestmark = pytest.mark.django_db


HOME = "https://elbadrgroupeg.store/"
THREADRIPPER = "amd-ryzen-threadripper-pro-7985wx-64-core-str5-cpu"
RYZEN_5500F = "amd-ryzen-5-5500f-tray-6-core-am4-cpu"
RYZEN_9850X3D = "amd-ryzen-7-9850x3d-am5-desktop-cpu"
RYZEN_5950X = "amd-ryzen-9-5950x-16-core-3-4-ghz-socket-am4-105w-100"
RYZEN_3600 = "amd-ryzen-5-3600"
MSI_H610M = "msi-pro-h610m-s-ddr4-micro-atx-motherboard-lga1700"
ASUS_B850M = "asus-tuf-gaming-b850m-plus-wifi7-w"
GIGABYTE_B760M = "gigabyte-b760m-aorus-elite-ax-ddr4"


@pytest.fixture
def el_badr():
    """El Badr with five CPUs on two pages, and three motherboards."""
    site = RetailerSite("el-badr", HOME)
    site.serve_saved("cpu", "el_badr/cpu-1.html")
    site.serve_saved("cpu?page=2", "el_badr/cpu-2.html")
    site.serve_saved("?path=107_33", "el_badr/motherboard-1.html")
    for cpu in [THREADRIPPER, RYZEN_5500F, RYZEN_9850X3D, RYZEN_5950X, RYZEN_3600]:
        site.serve_saved(cpu, "el_badr/listing-threadripper-7985wx.html")
    site.serve_saved(MSI_H610M, "el_badr/listing-msi-h610m-s.html")
    for motherboard in [ASUS_B850M, GIGABYTE_B760M]:
        site.serve_saved(motherboard, "el_badr/listing-asus-b850m-plus-w.html")
    return site


def by_address(listings):
    return {listing.url.removeprefix(HOME): listing for listing in listings}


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
