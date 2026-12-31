"""El Badr's website, as saved pages."""

from .retailer_site import RetailerSite

HOME = "https://elbadrgroupeg.store/"
THREADRIPPER = "amd-ryzen-threadripper-pro-7985wx-64-core-str5-cpu"
RYZEN_5500F = "amd-ryzen-5-5500f-tray-6-core-am4-cpu"
RYZEN_9850X3D = "amd-ryzen-7-9850x3d-am5-desktop-cpu"
RYZEN_5950X = "amd-ryzen-9-5950x-16-core-3-4-ghz-socket-am4-105w-100"
RYZEN_3600 = "amd-ryzen-5-3600"
MSI_H610M = "msi-pro-h610m-s-ddr4-micro-atx-motherboard-lga1700"
ASUS_B850M = "asus-tuf-gaming-b850m-plus-wifi7-w"
GIGABYTE_B760M = "gigabyte-b760m-aorus-elite-ax-ddr4"


def el_badr_site():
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
