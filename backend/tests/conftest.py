import re

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone
from django.utils.choices import flatten_choices

from catalog.models import Category
from crawl.el_badr import ElBadrSpider

from .el_badr_site import by_address, el_badr_site, serve_other_categories

REQUIRED = {
    "cpu": {"manufacturer": "AMD", "name": "Ryzen 5 7600", "part_number": "100-100001015BOX"},
    "motherboard": {
        "manufacturer": "MSI",
        "name": "PRO B650M-A WIFI",
        "part_number": "7D77-001R",
    },
    "memory": {
        "manufacturer": "Kingston",
        "name": "FURY Beast 32GB",
        "part_number": "KF560C30BBK2-32",
    },
    "storage": {"manufacturer": "Samsung", "name": "990 PRO 2TB", "part_number": "MZ-V9P2T0BW"},
    "graphics_card": {
        "manufacturer": "Gigabyte",
        "name": "RTX 5070 WINDFORCE",
        "part_number": "GV-N5070WF3OC-12GD",
    },
    "power_supply": {"manufacturer": "Corsair", "name": "RM750e", "part_number": "CP-9020295"},
    "case": {"manufacturer": "Lian Li", "name": "LANCOOL 216", "part_number": "G99.LAN216X.00"},
    "cooler": {"manufacturer": "DeepCool", "name": "AK400", "part_number": "R-AK400-BKNNMN-G-1"},
}


class Maintainer:
    """Drives the admin the way the maintainer's browser does."""

    def __init__(self):
        user = get_user_model().objects.create_superuser("maintainer", password="secret")
        self.browser = Client()
        self.browser.force_login(user)

    def add_cpu_generation(self, name):
        response = self.browser.post("/admin/catalog/cpugeneration/add/", {"name": name})
        assert response.status_code == 302, response.context["errors"]

    def add_chipset(self, name):
        response = self.browser.post("/admin/catalog/chipset/add/", {"name": name})
        assert response.status_code == 302, response.context["errors"]

    def add_product(self, category, **fields):
        response = self.submit_new_product(category, **fields)
        assert response.status_code == 302, response.context["errors"]

    def submit_new_product(self, category, **fields):
        return self._submit(f"{self._screen(category)}add/", REQUIRED[category] | fields)

    def edit_product(self, category, product_id, **fields):
        url = f"{self._screen(category)}{product_id}/change/"
        response = self._submit(url, self.form_values(category, product_id) | fields)
        assert response.status_code == 302, response.context["errors"]

    def form_values(self, category, product_id):
        """What the edit screen currently shows."""
        return self._form_values(f"{self._screen(category)}{product_id}/change/")

    def _form_values(self, url):
        form = self.browser.get(url).context["adminform"].form
        return {
            name: "" if (value := form[name].value()) is None else value for name in form.fields
        }

    def products(self, category, **filters):
        """The rows of a category's screen."""
        return self._rows(category.replace("_", ""), filters)

    def _screen(self, category):
        """Where the admin lists a category. Django names it after the model."""
        return f"/admin/catalog/{category.replace('_', '')}/"

    def listings(self):
        """The rows of the Listings screen."""
        return self._rows("listing")

    def upload(self, *files, retailer="el-badr", saved_on=None):
        """Uploads saved pages, and returns the report that the screen then shows."""
        response = self.submit_upload(*files, retailer=retailer, saved_on=saved_on)
        assert response.context["report"], response.context["form"].errors
        return response.context["report"]

    def submit_upload(self, *files, retailer="el-badr", saved_on=None):
        fields = {"retailer": retailer, "files": files}
        fields["saved_on"] = (saved_on or timezone.localdate()).isoformat()
        return self.browser.post("/admin/catalog/listing/upload/", fields)

    def review_queue(self, **filters):
        """The rows of the review queue. It shows Listings awaiting review unless told otherwise."""
        return self._rows("listingreview", filters)

    def review(self, listing, **decision):
        """Give the Product to match by part number, or ignored=True. With neither, it is undone."""
        response = self.submit_review(listing, **decision)
        assert response.status_code == 302, response.context["errors"]

    def submit_review(self, listing, product=None, ignored=False):
        url = self._review_url(listing)
        page = self.browser.get(url).context
        fields = {}
        if product:
            fields["product"] = self._option_value(page["adminform"].form, "product", product)
        if ignored:
            fields["ignored"] = "on"
        for inline in page["inline_admin_formsets"]:
            management = inline.formset.management_form
            fields |= {management.add_prefix(k): v for k, v in management.initial.items()}
        return self.browser.post(url, fields)

    def ignore_together(self, listings, **filters):
        """Ignores several Listings from the list itself."""
        response = self.browser.post(
            "/admin/catalog/listingreview/",
            {"action": "ignore", "_selected_action": [listing.pk for listing in listings]},
            query_params=filters,
        )
        assert response.status_code == 302

    def new_product_from(self, listing):
        """What the form shows when creating a Product from a Listing."""
        return self._form_values(self._new_product_url(listing))

    def add_product_from(self, listing, **fields):
        response = self.submit_new_product_from(listing, **fields)
        assert response.status_code == 302, response.context["errors"]
        return response

    def submit_new_product_from(self, listing, **fields):
        return self.submit_page(self.new_product_page(listing), **fields)

    def new_product_page(self, listing):
        """The open form for creating a Product from a Listing, to submit later."""
        url = self._new_product_url(listing)
        return url, self._form_values(url)

    def submit_page(self, page, **fields):
        url, values = page
        return self._submit(url, values | fields)

    def _new_product_url(self, listing):
        """Where the link on the review screen leads."""
        page = self.browser.get(self._review_url(listing)).content.decode()
        [url] = re.findall(r'href="(/admin/catalog/\w+/add/\?[^"]+)"', page)
        return url

    def decisions(self, listing):
        """Every decision about a Listing, newest first."""
        page = self.browser.get(self._review_url(listing))
        [decisions] = page.context["inline_admin_formsets"]
        return [form.instance for form in decisions.formset.forms]

    def products_to_match(self, listing):
        """The Products offered as a Match for this Listing."""
        form = self.browser.get(self._review_url(listing)).context["adminform"].form
        choices = flatten_choices(form.fields["product"].choices)
        return [str(label) for value, label in choices if value]

    def suggestions(self, listing):
        """The part numbers of the Products suggested on the review screen, best first."""
        return self._suggested_in(self.browser.get(self._review_url(listing)).content.decode())

    def suggestions_in_queue(self, listing):
        """The same, as the review queue's own list shows them."""
        page = self.browser.get("/admin/catalog/listingreview/").content.decode()
        [row] = [row for row in page.split("<tr>") if self._review_url(listing) in row]
        return self._suggested_in(row)

    def _suggested_in(self, html):
        shown = re.findall(r'<ol class="likely-products">(.*?)</ol>', html)
        assert len(shown) <= 1
        # A Product's label ends with its part number in brackets.
        return re.findall(r"\(([^()]*)\)</li>", "".join(shown))

    def _review_url(self, listing):
        return f"/admin/catalog/listingreview/{listing.pk}/change/"

    def last_successful_crawl(self, retailer):
        """As the Retailers screen shows it."""
        return self._retailer_column(retailer, "last_successful_crawl_at")

    def last_successful_crawl_took(self, retailer):
        """As the Retailers screen shows it."""
        return self._retailer_column(retailer, "crawl_took")

    def _retailer_column(self, retailer, column):
        page = self.browser.get("/admin/catalog/retailer/").content.decode()
        [row] = [row for row in page.split("<tr>") if f">{retailer}</a>" in row]
        [shown] = re.findall(rf"field-{column}[^>]*>([^<]*)<", row)
        return shown

    def crawl_failures(self):
        return self._rows("crawlfailure")

    def price_checks(self, listing):
        """Every check on a Listing's own screen, newest first."""
        page = self.browser.get(f"/admin/catalog/listing/{listing.pk}/change/")
        [checks] = page.context["inline_admin_formsets"]
        return [form.instance for form in checks.formset.forms]

    def _rows(self, model, filters=None):
        page = self.browser.get(f"/admin/catalog/{model}/", filters)
        assert page.status_code == 200
        return list(page.context["cl"].result_list)

    def _submit(self, url, fields):
        """BIOS support is given as rows of labels: (CPU generation, support, minimum version)."""
        rows = fields.pop("bios_support", [])
        page = self.browser.get(url).context
        form = page["adminform"].form
        for name in ("socket", "generation", "chipset"):
            if label := fields.get(name):
                fields[name] = self._option_value(form, name, label)
        if "sockets" in fields:
            fields["sockets"] = [
                self._option_value(form, "sockets", label) for label in fields["sockets"]
            ]
        for inline in page["inline_admin_formsets"]:
            prefix = inline.formset.prefix
            fields |= {f"{prefix}-TOTAL_FORMS": len(rows), f"{prefix}-INITIAL_FORMS": 0}
            for number, (generation, level, minimum_version) in enumerate(rows):
                empty = inline.formset.empty_form
                fields |= {
                    f"{prefix}-{number}-generation": self._option_value(
                        empty, "generation", generation
                    ),
                    f"{prefix}-{number}-level": self._option_value(empty, "level", level),
                    f"{prefix}-{number}-minimum_version": minimum_version,
                }
        return self.browser.post(url, fields)

    def _option_value(self, form, field, label):
        """The submitted value behind a dropdown label, or a Product's part number."""
        choices = form.fields[field].choices
        values = {
            str(value)
            for value, text in flatten_choices(choices)
            if label in (text, str(value)) or str(text).endswith(f"({label})")
        }
        assert len(values) == 1, f"{label!r} is not one option of {field}"
        return values.pop()


@pytest.fixture
def maintainer(db):
    return Maintainer()


@pytest.fixture(autouse=True)
def crawl_as_often_as_needed(settings):
    settings.HOURS_BETWEEN_CRAWLS = 0


@pytest.fixture
def el_badr(monkeypatch):
    """El Badr with only two categories, which is enough for most tests."""
    two = {each: ElBadrSpider.categories[each] for each in [Category.CPU, Category.MOTHERBOARD]}
    monkeypatch.setattr(ElBadrSpider, "categories", two)
    return el_badr_site()


@pytest.fixture
def whole_el_badr():
    """El Badr with every category that is crawled."""
    site = el_badr_site()
    serve_other_categories(site)
    return site


@pytest.fixture
def sold_as(el_badr, maintainer, client):
    """Adds a Product, matches crawled Listings to it, and returns its id."""
    el_badr.crawl()
    listings = by_address(maintainer.listings())

    def add(category, *addresses, **specs):
        maintainer.add_product(category, part_number="SOLD", **specs)
        for address in addresses:
            maintainer.review(listings[address], product="SOLD")
        [product] = client.get(f"/api/products?category={category}").json()
        return product["id"]

    return add
