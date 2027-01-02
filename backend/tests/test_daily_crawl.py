"""The daily crawl runs without help: Listings disappear and return, and crawls fail."""

import re
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone
from django.utils.formats import date_format

from catalog.models import Category, Retailer
from crawl.el_badr import ElBadrSpider
from crawl.runner import SETTINGS, SPIDERS

from .el_badr_site import (
    ASUS_B850M,
    GIGABYTE_B760M,
    HOME,
    MSI_H610M,
    by_address,
    el_badr_site,
    remove_msi_h610m,
    return_msi_h610m,
)
from .public_api import offers
from .retailer_site import served_by

pytestmark = pytest.mark.django_db

CATEGORY = re.compile(r"cpu(\?|$)|\?path=")


@pytest.fixture(autouse=True)
def two_missed_crawls(settings):
    settings.MISSED_CRAWLS_BEFORE_UNAVAILABLE = 2


@pytest.fixture
def matched(el_badr, maintainer):
    """The MSI motherboard is an Offer for the Product "RIGHT"."""
    maintainer.add_product("motherboard", part_number="RIGHT")
    el_badr.crawl()
    maintainer.review(by_address(maintainer.listings())[MSI_H610M], product="RIGHT")


def test_an_offer_becomes_unavailable_after_its_listing_is_missing_for_long_enough(
    matched, el_badr, client
):
    [before] = offers(client)["RIGHT"]
    remove_msi_h610m(el_badr)

    el_badr.crawl()
    assert offers(client)["RIGHT"] == [before]

    el_badr.crawl()
    # The last known price and its time stay, but it can no longer be bought.
    assert offers(client)["RIGHT"] == [before | {"available": False, "in_stock": False}]


def test_the_number_of_missed_crawls_is_configurable(matched, el_badr, client, settings):
    settings.MISSED_CRAWLS_BEFORE_UNAVAILABLE = 1
    remove_msi_h610m(el_badr)

    el_badr.crawl()

    assert offers(client)["RIGHT"][0]["available"] is False


def test_an_offer_becomes_available_again_when_its_listing_returns(matched, el_badr, client):
    remove_msi_h610m(el_badr)
    el_badr.crawl()
    el_badr.crawl()
    return_msi_h610m(el_badr)

    el_badr.crawl()

    [offer] = offers(client)["RIGHT"]
    assert offer["available"] is True
    assert offer["in_stock"] is True

    # It has to be missing for as long as before, all over again.
    remove_msi_h610m(el_badr)
    el_badr.crawl()
    assert offers(client)["RIGHT"][0]["available"] is True


def fail_to_load(site):
    site.serve("cpu?page=2", "Bad gateway", status=502)


def say_it_is_busy(site):
    site.serve("cpu", "Server busy", status=503)


def lose_robots_txt(site):
    site.disconnect("robots.txt")


def change_the_design(site):
    site.serve("?path=107_33", "<html><h1>Our new shop</h1></html>")


def overlook_a_listing(site):
    remove_msi_h610m(site, shown="1 to 3 of 3")


def show_an_unreadable_price(site):
    site.serve_saved("?path=107_33", "el_badr/motherboard-1.html", replace={"3,999EGP": "Call us"})


FAILURES = [
    fail_to_load,
    say_it_is_busy,
    lose_robots_txt,
    change_the_design,
    overlook_a_listing,
    show_an_unreadable_price,
]


@pytest.mark.parametrize("fail", FAILURES)
def test_a_failed_crawl_never_counts_a_listing_as_missing(matched, el_badr, client, settings, fail):
    settings.MISSED_CRAWLS_BEFORE_UNAVAILABLE = 1
    remove_msi_h610m(el_badr)
    fail(el_badr)

    el_badr.crawl()

    [offer] = offers(client)["RIGHT"]
    assert offer["available"] is True
    assert offer["in_stock"] is True
    assert offer["price_egp"] == "3999.00"


def test_an_available_offer_comes_before_an_unavailable_one(matched, el_badr, maintainer, client):
    listings = by_address(maintainer.listings())
    for address in [ASUS_B850M, GIGABYTE_B760M]:
        maintainer.review(listings[address], product="RIGHT")
    remove_msi_h610m(el_badr)
    el_badr.crawl()
    el_badr.crawl()

    shown = [offer["url"].removeprefix(HOME) for offer in offers(client)["RIGHT"]]

    # Even one that is out of stock without a price.
    assert shown == [ASUS_B850M, GIGABYTE_B760M, MSI_H610M]


OTHER_HOME = "https://other.example/"


class OtherSpider(ElBadrSpider):
    name = "other"
    home = OTHER_HOME
    allowed_domains = ["other.example"]
    categories = {Category.CPU: [f"{home}cpu"], Category.MOTHERBOARD: [f"{home}?path=107_33"]}


@pytest.fixture
def other(monkeypatch, db):
    """A second Retailer, crawled after El Badr."""
    Retailer.objects.create(name="Other", slug="other", website=OTHER_HOME)
    monkeypatch.setitem(SPIDERS, "other", OtherSpider)
    return el_badr_site("other", OTHER_HOME)


@pytest.fixture
def daily_crawl(monkeypatch, el_badr, other):
    """Runs the command as the schedule does, against both saved sites."""
    for name, value in ({"DOWNLOAD_DELAY": 0} | served_by(el_badr, other)).items():
        monkeypatch.setitem(SETTINGS, name, value)
    return lambda *retailers: call_command("crawl", *retailers)


@pytest.fixture(autouse=True)
def maintainer_email(settings):
    settings.ADMINS = ["maintainer@example.com"]


def test_the_daily_crawl_covers_every_retailer(daily_crawl, maintainer, mailoutbox):
    daily_crawl()

    crawled = [listing.retailer.name for listing in maintainer.listings()]
    assert crawled.count("El Badr") == crawled.count("Other") == 8
    assert mailoutbox == []


def test_one_retailer_can_be_crawled_alone(daily_crawl, el_badr, other):
    daily_crawl("other")

    assert el_badr.requests == []
    assert other.requests != []


@pytest.mark.parametrize("fail", FAILURES)
def test_a_failed_crawl_alerts_the_maintainer_and_does_not_stop_the_next(
    daily_crawl, el_badr, maintainer, mailoutbox, fail
):
    fail(el_badr)

    # A failing exit status also tells whatever runs the schedule.
    with pytest.raises(CommandError, match="el-badr"):
        daily_crawl()

    [alert] = mailoutbox
    assert alert.to == ["maintainer@example.com"]
    assert "failed" in alert.subject
    assert "el-badr" in alert.subject
    [failure] = maintainer.crawl_failures()
    assert failure.url in alert.body
    assert failure.reason in alert.body
    assert maintainer.last_successful_crawl("El Badr") == "Never"
    assert maintainer.last_successful_crawl("Other") != "Never"


def test_a_crawler_that_breaks_alerts_the_maintainer_and_does_not_stop_the_next(
    daily_crawl, monkeypatch, maintainer, mailoutbox
):
    # Its Retailer was never added. It comes first, in alphabetical order.
    monkeypatch.setitem(SPIDERS, "broken", OtherSpider)

    with pytest.raises(CommandError, match="broken"):
        daily_crawl()

    [alert] = mailoutbox
    assert "broken" in alert.subject
    assert "DoesNotExist" in alert.body
    assert maintainer.last_successful_crawl("El Badr") != "Never"
    assert maintainer.last_successful_crawl("Other") != "Never"


def test_an_alert_that_cannot_be_sent_does_not_stop_the_next(
    daily_crawl, el_badr, maintainer, monkeypatch
):
    change_the_design(el_badr)

    def refuse(*args, **kwargs):
        raise ConnectionRefusedError("No mail server")

    monkeypatch.setattr("django.core.mail.backends.locmem.EmailBackend.send_messages", refuse)

    with pytest.raises(CommandError, match="el-badr"):
        daily_crawl()

    assert maintainer.last_successful_crawl("Other") != "Never"


def test_a_part_number_page_that_changed_is_reported_without_failing_the_crawl(
    daily_crawl, el_badr, maintainer, mailoutbox
):
    """Every price was still read, so what is missing is known."""
    el_badr.serve(MSI_H610M, "<html><h1>Our new shop</h1></html>")

    daily_crawl()

    [alert] = mailoutbox
    assert "failed" not in alert.subject
    assert HOME + MSI_H610M in alert.body
    assert maintainer.last_successful_crawl("El Badr") != "Never"


def test_the_admin_shows_the_last_successful_crawl(el_badr, maintainer):
    assert maintainer.last_successful_crawl("El Badr") == "Never"
    el_badr.crawl()
    retailer = Retailer.objects.get(slug="el-badr")
    successful_at = timezone.localtime(retailer.last_successful_crawl_at)
    assert (timezone.now() - successful_at).total_seconds() < 60
    shown = maintainer.last_successful_crawl("El Badr")
    assert shown == date_format(successful_at, "DATETIME_FORMAT")

    change_the_design(el_badr)
    el_badr.crawl()

    retailer.refresh_from_db()
    assert timezone.localtime(retailer.last_successful_crawl_at) == successful_at


def test_the_admin_shows_how_long_the_last_successful_crawl_took(el_badr, maintainer):
    assert maintainer.last_successful_crawl_took("El Badr") == "Not known"
    el_badr.serve("robots.txt", "User-agent: *\nCrawl-delay: 0.2\n")
    el_badr.crawl()
    # At least eleven pages follow robots.txt, each 0.2 seconds after the one before.
    shown = maintainer.last_successful_crawl_took("El Badr")
    hours, minutes, seconds = map(int, shown.split(":"))
    assert (hours, minutes) == (0, 0)
    assert 2 <= seconds < 30

    # A crawl that is cut short would make it look faster.
    change_the_design(el_badr)
    el_badr.serve("robots.txt", "User-agent: *\nDisallow:\n")
    el_badr.crawl()

    assert maintainer.last_successful_crawl_took("El Badr") == shown


def test_the_command_says_how_long_every_crawl_took(daily_crawl, el_badr, capsys):
    change_the_design(el_badr)

    with pytest.raises(CommandError, match="el-badr"):
        daily_crawl()

    shown = capsys.readouterr().out
    assert re.search(r"el-badr: checked \d+ Listings in 0:00:\d\d, with 1 failures", shown)
    assert re.search(r"other: checked 8 Listings in 0:00:\d\d, with 0 failures", shown)


def test_a_page_that_repeats_another_is_a_failure(daily_crawl, el_badr, maintainer, mailoutbox):
    """Such as from a stale cache. The Listings of the real page are not missing."""
    el_badr.serve_saved("cpu?page=2", "el_badr/cpu-1.html")

    with pytest.raises(CommandError, match="el-badr"):
        daily_crawl()

    [failure] = maintainer.crawl_failures()
    assert failure.url == HOME + "cpu?page=2"
    assert failure.reason in mailoutbox[0].body


def test_a_page_that_leads_back_to_another_is_a_failure(
    daily_crawl, el_badr, maintainer, mailoutbox
):
    el_badr.serve("cpu?page=2", status=302, headers={"Location": HOME + "cpu"})

    with pytest.raises(CommandError, match="el-badr"):
        daily_crawl()

    [failure] = maintainer.crawl_failures()
    assert failure.url == HOME + "cpu?page=2"
    assert failure.url in mailoutbox[0].body


def test_a_retailer_that_asks_for_a_very_slow_crawl_does_not_hold_up_the_next(
    daily_crawl, el_badr, maintainer, mailoutbox
):
    el_badr.serve("robots.txt", "User-agent: *\nCrawl-delay: 86400\n")

    with pytest.raises(CommandError, match="el-badr"):
        daily_crawl()

    assert el_badr.requested == ["robots.txt"]
    assert "86400" in mailoutbox[0].body
    assert maintainer.last_successful_crawl("Other") != "Never"


def test_a_crawl_that_takes_too_long_is_stopped(daily_crawl, el_badr, monkeypatch, mailoutbox):
    monkeypatch.setitem(SETTINGS, "CLOSESPIDER_TIMEOUT", 0.5)
    el_badr.serve("robots.txt", "User-agent: *\nCrawl-delay: 0.4\n")

    with pytest.raises(CommandError, match="el-badr"):
        daily_crawl("el-badr")

    assert len(el_badr.requested) < 5
    assert HOME + "?path=107_33" in mailoutbox[0].body or "cpu?page=2" in mailoutbox[0].body


def opened(site):
    """The Listings whose own page was requested."""
    return [path for path in site.requested if path != "robots.txt" and not CATEGORY.match(path)]


def test_only_so_many_new_listings_are_opened_by_each_crawl(el_badr, maintainer, settings):
    settings.LISTINGS_OPENED_PER_CRAWL = 3
    el_badr.crawl()

    # Every price is read straight away. Only part numbers have to wait.
    assert len(maintainer.listings()) == 8
    first = opened(el_badr)
    assert len(first) == 3
    assert maintainer.crawl_failures() == []
    assert maintainer.last_successful_crawl("El Badr") != "Never"

    el_badr.crawl()
    second = opened(el_badr)
    assert len(second) == 3
    assert set(first).isdisjoint(second)


@pytest.fixture
def once_a_night(settings):
    settings.HOURS_BETWEEN_CRAWLS = 20


def started_hours_ago(hours):
    Retailer.objects.filter(slug="el-badr").update(
        last_crawl_started_at=timezone.now() - timedelta(hours=hours)
    )


@pytest.mark.parametrize("fail", [None, fail_to_load, lose_robots_txt])
def test_a_retailer_is_not_crawled_again_too_soon(
    once_a_night, daily_crawl, el_badr, maintainer, mailoutbox, fail
):
    """Even if the last crawl failed, so that trying again cannot get us blocked."""
    if fail:
        fail(el_badr)
    el_badr.crawl()
    el_badr.requests = []

    with pytest.raises(CommandError, match="el-badr"):
        daily_crawl()

    assert el_badr.requested == []
    assert "too soon" in mailoutbox[0].body
    assert "too soon" in maintainer.crawl_failures()[0].reason
    assert maintainer.last_successful_crawl("Other") != "Never"


def test_a_crawl_that_was_too_soon_does_not_postpone_the_next(once_a_night, el_badr):
    el_badr.crawl()
    started_hours_ago(19)
    assert not el_badr.crawl().successful
    assert el_badr.requested == []

    started_hours_ago(21)
    assert el_badr.crawl().successful


def in_an_hour():
    return format_datetime(datetime.now(UTC) + timedelta(hours=1), usegmt=True)


@pytest.mark.parametrize("page", ["robots.txt", "cpu", MSI_H610M])
@pytest.mark.parametrize("wait", [lambda: "3600", in_an_hour], ids=["seconds", "date"])
def test_a_busy_retailer_is_not_contacted_before_it_said_to_come_back(
    daily_crawl, el_badr, maintainer, mailoutbox, page, wait
):
    el_badr.serve(page, "Server busy", status=503, headers={"Retry-After": wait()})
    el_badr.crawl()
    el_badr.requests = []

    with pytest.raises(CommandError, match="el-badr"):
        daily_crawl()

    assert el_badr.requested == []
    assert "come back" in mailoutbox[0].body
    assert "come back" in maintainer.crawl_failures()[0].reason
    assert maintainer.last_successful_crawl("Other") != "Never"


def test_a_busy_retailer_is_crawled_again_once_the_time_has_passed(el_badr):
    el_badr.serve("cpu", "Server busy", status=503, headers={"Retry-After": "3600"})
    el_badr.crawl()
    el_badr.serve_saved("cpu", "el_badr/cpu-1.html")
    Retailer.objects.filter(slug="el-badr").update(busy_until=timezone.now())

    assert el_badr.crawl().successful


@pytest.mark.parametrize("wait", ["soon", "-5", "0", ""])
def test_a_wait_that_makes_no_sense_does_not_stop_the_next_crawl(el_badr, wait):
    el_badr.serve("cpu", "Server busy", status=503, headers={"Retry-After": wait})
    el_badr.crawl()
    el_badr.serve_saved("cpu", "el_badr/cpu-1.html")

    assert el_badr.crawl().successful


def test_an_endless_wait_is_cut_to_a_month(el_badr):
    el_badr.serve("cpu", "Server busy", status=503, headers={"Retry-After": "9" * 30})
    el_badr.crawl()

    busy_until = Retailer.objects.get(slug="el-badr").busy_until
    assert timedelta(days=29) < busy_until - timezone.now() <= timedelta(days=30)
