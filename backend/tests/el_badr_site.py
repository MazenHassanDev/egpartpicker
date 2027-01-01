"""El Badr's website, as saved pages."""

import re

from .retailer_site import PAGES, RetailerSite

HOME = "https://elbadrgroupeg.store/"
THREADRIPPER = "amd-ryzen-threadripper-pro-7985wx-64-core-str5-cpu"
RYZEN_5500F = "amd-ryzen-5-5500f-tray-6-core-am4-cpu"
RYZEN_9850X3D = "amd-ryzen-7-9850x3d-am5-desktop-cpu"
RYZEN_5950X = "amd-ryzen-9-5950x-16-core-3-4-ghz-socket-am4-105w-100"
RYZEN_3600 = "amd-ryzen-5-3600"
MSI_H610M = "msi-pro-h610m-s-ddr4-micro-atx-motherboard-lga1700"
ASUS_B850M = "asus-tuf-gaming-b850m-plus-wifi7-w"
GIGABYTE_B760M = "gigabyte-b760m-aorus-elite-ax-ddr4"


def el_badr_site(slug="el-badr", home=HOME):
    """El Badr with five CPUs on two pages, and three motherboards."""
    site = RetailerSite(slug, home)
    site.serve_saved("cpu", "el_badr/cpu-1.html")
    site.serve_saved("cpu?page=2", "el_badr/cpu-2.html")
    site.serve_saved("?path=107_33", "el_badr/motherboard-1.html")
    for cpu in [THREADRIPPER, RYZEN_5500F, RYZEN_9850X3D, RYZEN_5950X, RYZEN_3600]:
        site.serve_saved(cpu, "el_badr/listing-threadripper-7985wx.html")
    site.serve_saved(MSI_H610M, "el_badr/listing-msi-h610m-s.html")
    for motherboard in [ASUS_B850M, GIGABYTE_B760M]:
        site.serve_saved(motherboard, "el_badr/listing-asus-b850m-plus-w.html")
    return site


def serve_other_categories(site):
    """Adds two Listings in each of the six categories that `el_badr_site` leaves out.

    Three of the addresses for storage show the same two drives.
    """
    for address, page in [
        ("?path=18", "memory"),
        ("?path=24", "graphics-card"),
        ("?path=108", "storage"),
        ("?path=108_34", "storage"),
        ("?path=108_34_78", "storage"),
        ("?path=108_34_76", "storage"),
        ("?path=57", "power-supply"),
        ("?path=25", "case"),
        ("?path=62", "cooler"),
    ]:
        file = f"el_badr/{page}-1.html"
        site.serve_saved(address, file)
        for listing in re.findall(rf'class="name"><a href="{HOME}([^"?]+)', saved_text(file)):
            site.serve_saved(listing, "el_badr/listing-asus-b850m-plus-w.html")


def saved_text(file):
    return (PAGES / file).read_text()


def remove_msi_h610m(site, shown="1 to 2 of 2"):
    """El Badr no longer sells its first motherboard."""
    page = (PAGES / "el_badr/motherboard-1.html").read_text()
    card = page[page.index(card_start(8140)) : page.index(card_start(8086))]
    site.serve_saved(
        "?path=107_33",
        "el_badr/motherboard-1.html",
        replace={card: "", "1 to 3 of 3": shown},
    )


def return_msi_h610m(site):
    site.serve_saved("?path=107_33", "el_badr/motherboard-1.html")


def card_start(product_id):
    return f'<div class="product-layout  " data-product-id="{product_id}">'


def by_address(listings):
    return {listing.url.removeprefix(HOME): listing for listing in listings}
