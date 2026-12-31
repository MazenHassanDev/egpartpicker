"""Crawled Listings wait for the maintainer, whose Matches put Offers on the website."""

from datetime import datetime

import pytest
from django.utils import timezone

from catalog.models import Listing

from .el_badr_site import ASUS_B850M, GIGABYTE_B760M, HOME, MSI_H610M, RYZEN_3600, by_address

pytestmark = pytest.mark.django_db


def test_new_listings_wait_in_the_review_queue(el_badr, maintainer):
    el_badr.crawl()

    waiting = by_address(maintainer.review_queue())

    assert len(waiting) == 8
    assert set(waiting) == set(by_address(maintainer.listings()))


@pytest.fixture
def crawled(el_badr, maintainer):
    """Listings by address, after one crawl."""
    el_badr.crawl()
    return by_address(maintainer.listings())


def offers(client, category="motherboard"):
    """The Offers of each Product, by part number."""
    products = client.get(f"/api/products?category={category}").json()
    return {product["part_number"]: product["offers"] for product in products}


def test_a_listing_without_a_match_never_produces_an_offer(el_badr, maintainer, client):
    # Even the part number is the same, but nobody has approved the Match.
    maintainer.add_product("motherboard", manufacturer="MSI", part_number="911-7E44-013")

    el_badr.crawl()
    el_badr.crawl()

    assert by_address(maintainer.listings())[MSI_H610M].part_number == "911-7E44-013"
    assert offers(client) == {"911-7E44-013": []}


def test_a_matched_listing_is_an_offer_for_its_product(crawled, maintainer, client):
    maintainer.add_product("motherboard", part_number="RIGHT")
    maintainer.add_product("motherboard", part_number="OTHER")

    maintainer.review(crawled[MSI_H610M], product="RIGHT")

    shown = offers(client)
    assert shown["OTHER"] == []
    [offer] = shown["RIGHT"]
    checked_at = datetime.fromisoformat(offer.pop("checked_at"))
    assert abs((timezone.now() - checked_at).total_seconds()) < 60
    assert offer == {
        "retailer": "El Badr",
        "price_egp": "3999.00",
        "in_stock": True,
        "url": HOME + MSI_H610M,
    }
    assert MSI_H610M not in by_address(maintainer.review_queue())
    assert set(by_address(maintainer.review_queue(review="matched"))) == {MSI_H610M}


def test_an_offer_follows_the_latest_price_check(crawled, el_badr, maintainer, client):
    maintainer.add_product("motherboard", part_number="RIGHT")
    maintainer.review(crawled[MSI_H610M], product="RIGHT")
    el_badr.serve_saved(
        "?path=107_33", "el_badr/motherboard-1.html", replace={"3,999EGP": "4,250EGP"}
    )

    el_badr.crawl()

    [offer] = offers(client)["RIGHT"]
    assert offer["price_egp"] == "4250.00"
    assert MSI_H610M not in by_address(maintainer.review_queue())


def test_the_offer_to_buy_comes_first(crawled, maintainer, client):
    maintainer.add_product("motherboard", part_number="RIGHT")
    for address in [GIGABYTE_B760M, ASUS_B850M, MSI_H610M]:
        maintainer.review(crawled[address], product="RIGHT")

    shown = offers(client)["RIGHT"]

    # In stock and cheapest, in stock, then out of stock without a price.
    assert [offer["url"].removeprefix(HOME) for offer in shown] == [
        MSI_H610M,
        ASUS_B850M,
        GIGABYTE_B760M,
    ]
    assert shown[-1]["price_egp"] is None
    assert shown[-1]["in_stock"] is False


def test_only_products_of_the_same_category_can_be_matched(crawled, maintainer):
    maintainer.add_product("cpu", part_number="A-CPU")
    maintainer.add_product("motherboard", part_number="A-BOARD")

    [product] = maintainer.products_to_match(crawled[RYZEN_3600])

    assert "A-CPU" in product


def test_a_product_can_be_created_from_a_listing(crawled, maintainer, client):
    listing = crawled[MSI_H610M]
    form = maintainer.new_product_from(listing)
    assert form["name"] == listing.title
    assert form["part_number"] == "911-7E44-013"

    response = maintainer.add_product_from(
        listing, manufacturer="MSI", name="PRO H610M-S DDR4", memory_type="DDR4"
    )

    [product] = client.get("/api/products?category=motherboard").json()
    assert product["name"] == "PRO H610M-S DDR4"
    assert product["specs"]["memory_type"] == "DDR4"
    assert [offer["url"] for offer in product["offers"]] == [HOME + MSI_H610M]
    assert response.url == "/admin/catalog/listingreview/"
    assert MSI_H610M not in by_address(maintainer.review_queue())


@pytest.mark.parametrize("button", ["_save", "_addanother", "_continue"])
def test_a_listing_is_matched_only_to_the_product_created_from_it(
    crawled, maintainer, client, button
):
    """Whichever button saves it, the next Product has nothing to do with the Listing."""
    listing = crawled[MSI_H610M]
    saved = maintainer.add_product_from(listing, manufacturer="MSI", **{button: "Save"})

    assert saved.url == "/admin/catalog/listingreview/"
    assert len(offers(client)["911-7E44-013"]) == 1
    assert len(maintainer.decisions(listing)) == 1


def test_a_product_can_still_be_created_if_the_listing_changes_category(
    crawled, maintainer, client
):
    """A crawl can move the Listing while the maintainer fills in the form."""
    page = maintainer.new_product_page(crawled[MSI_H610M])
    Listing.objects.filter(pk=crawled[MSI_H610M].pk).update(category="cpu")

    maintainer.submit_page(page, manufacturer="MSI")

    assert len(offers(client)["911-7E44-013"]) == 1


def test_ignoring_several_listings_leaves_matches_alone(crawled, maintainer, client):
    maintainer.add_product("motherboard", part_number="RIGHT")
    maintainer.review(crawled[MSI_H610M], product="RIGHT")

    maintainer.ignore_together([crawled[MSI_H610M], crawled[RYZEN_3600]], review="all")

    assert len(offers(client)["RIGHT"]) == 1
    assert set(by_address(maintainer.review_queue(review="ignored"))) == {RYZEN_3600}


def test_a_known_manufacturer_is_recognised_in_the_title(crawled, maintainer):
    maintainer.add_product("cpu", manufacturer="AMD", part_number="ANOTHER")

    form = maintainer.new_product_from(crawled[RYZEN_3600])

    assert form["manufacturer"] == "AMD"
    assert form["name"] == "RYZEN 5 3600 3.6 GHz AM4"


def test_a_listing_is_not_matched_when_its_product_is_rejected(crawled, maintainer, client):
    maintainer.add_product("motherboard", manufacturer="MSI", part_number="911-7E44-013")

    repeated = maintainer.submit_new_product_from(crawled[MSI_H610M], manufacturer="MSI")

    assert "already exists" in str(repeated.context["errors"])
    assert offers(client) == {"911-7E44-013": []}
    assert MSI_H610M in by_address(maintainer.review_queue())


def test_ignored_listings_do_not_return_after_later_crawls(crawled, el_badr, maintainer):
    maintainer.review(crawled[RYZEN_3600], ignored=True)
    maintainer.ignore_together([crawled[MSI_H610M], crawled[ASUS_B850M]])
    ignored = {RYZEN_3600, MSI_H610M, ASUS_B850M}

    el_badr.crawl()

    assert set(by_address(maintainer.review_queue())) == set(crawled) - ignored
    assert set(by_address(maintainer.review_queue(review="ignored"))) == ignored
    assert set(by_address(maintainer.review_queue(review="all"))) == set(crawled)


def test_a_wrong_match_can_be_corrected(crawled, maintainer, client):
    maintainer.add_product("motherboard", part_number="WRONG")
    maintainer.add_product("motherboard", part_number="RIGHT")
    listing = crawled[MSI_H610M]
    maintainer.review(listing, product="WRONG")

    maintainer.review(listing, product="RIGHT")

    shown = offers(client)
    assert shown["WRONG"] == []
    assert len(shown["RIGHT"]) == 1


@pytest.mark.parametrize("ignored", [True, False])
def test_a_match_can_be_undone(crawled, maintainer, client, ignored):
    maintainer.add_product("motherboard", part_number="WRONG")
    listing = crawled[MSI_H610M]
    maintainer.review(listing, product="WRONG")

    maintainer.review(listing, ignored=ignored)

    assert offers(client) == {"WRONG": []}
    assert (MSI_H610M in by_address(maintainer.review_queue())) is not ignored


def test_a_listing_cannot_be_both_matched_and_ignored(crawled, maintainer, client):
    maintainer.add_product("motherboard", part_number="RIGHT")

    response = maintainer.submit_review(crawled[MSI_H610M], product="RIGHT", ignored=True)

    assert "not both" in str(response.context["errors"])
    assert offers(client) == {"RIGHT": []}


def test_each_decision_is_recorded_with_its_time(crawled, maintainer):
    maintainer.add_product("motherboard", part_number="WRONG")
    listing = crawled[MSI_H610M]
    assert maintainer.decisions(listing) == []
    started = timezone.now()

    maintainer.review(listing, product="WRONG")
    maintainer.review(listing, product="WRONG")  # Saving again decides nothing new.
    maintainer.review(listing)
    maintainer.ignore_together([listing])
    maintainer.ignore_together([listing])
    maintainer.add_product_from(listing, manufacturer="MSI", part_number="RIGHT")

    decisions = maintainer.decisions(listing)
    assert [
        (decision.decision, decision.product and decision.product.part_number)
        for decision in decisions
    ] == [("matched", "RIGHT"), ("ignored", None), ("returned", None), ("matched", "WRONG")]
    times = [decision.decided_at for decision in decisions]
    assert times == sorted(times, reverse=True)
    assert started < times[-1] and times[0] < timezone.now()


def test_a_matched_product_cannot_be_deleted(crawled, maintainer, client):
    maintainer.add_product("motherboard", part_number="RIGHT")
    maintainer.review(crawled[MSI_H610M], product="RIGHT")
    [product] = client.get("/api/products?category=motherboard").json()
    delete = f"/admin/catalog/motherboard/{product['id']}/delete/"

    maintainer.browser.post(delete, {"post": "yes"})
    assert len(offers(client)["RIGHT"]) == 1

    # Once the Match is undone it can be, and the earlier decision is kept.
    maintainer.review(crawled[MSI_H610M])
    maintainer.browser.post(delete, {"post": "yes"})
    assert offers(client) == {}
    assert [d.decision for d in maintainer.decisions(crawled[MSI_H610M])] == ["returned", "matched"]
