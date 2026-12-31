"""What most visitors come for, in a real browser with the real website and backend."""

import pytest
from playwright.sync_api import expect

from tests.el_badr_site import ASUS_B850M, MSI_H610M, RYZEN_9850X3D

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def for_sale(sold_as):
    sold_as("cpu", RYZEN_9850X3D, socket="AM5")
    sold_as("motherboard", ASUS_B850M, MSI_H610M, socket="AM5")


def test_pick_parts_see_the_total_share_and_open_the_link(for_sale, website, browser):
    page = browser.new_page()
    page.goto(website)
    page.get_by_role("link", name="Start a Build").click()
    page.get_by_role("link", name="Choose a CPU").click()
    page.get_by_role("button", name="Add to Build: AMD Ryzen 5 7600").click()
    page.get_by_role("link", name="Choose a motherboard").click()
    page.get_by_role("button", name="Add to Build: MSI PRO B650M-A WIFI").click()
    expect(page.get_by_role("region", name="Total price")).to_contain_text("30,498")

    page.get_by_role("button", name="Create a link").click()
    link = page.get_by_role("region", name="Share").get_by_role("link")
    address = link.get_attribute("href")
    assert address.startswith(f"{website}/builds/")

    # Someone else's browser, which knows nothing of this Build.
    recipient = browser.new_page()
    recipient.goto(address)
    expect(recipient.get_by_role("heading", level=1)).to_have_text("Shared Build")
    cpu = recipient.get_by_role("region", name="CPU", exact=True)
    expect(cpu.get_by_role("link", name="AMD Ryzen 5 7600")).to_be_visible()
    motherboard = recipient.get_by_role("region", name="Motherboard", exact=True)
    expect(motherboard.get_by_role("link", name="MSI PRO B650M-A WIFI")).to_be_visible()
    expect(recipient.get_by_role("region", name="Total price")).to_contain_text("30,498")
    expect(recipient.get_by_role("region", name="Compatibility")).to_contain_text(
        "The CPU and motherboard both use socket"
    )
