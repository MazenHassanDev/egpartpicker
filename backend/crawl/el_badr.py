import re
from decimal import Decimal
from urllib.parse import urlsplit

from catalog.models import Category

from .reading import CategoryPage, FoundListing, Unreadable
from .spider import RetailerSpider

# Shown instead of a price on some Listings that are out of stock.
PLACEHOLDER_PRICE = 1
SHOWING = re.compile(r"Showing (\d+) to (\d+) of (\d+) \((\d+) Pages\)")
PAGE_NUMBER = re.compile(r"[?&]page=(\d+)")
PRICE = re.compile(r"(\d{1,3}(?:,\d{3})*|\d+)(\.\d+)?\s*EGP")
# How AMD and Intel part numbers start, unlike model names such as "i5-14400".
CPU_PART_NUMBER = re.compile(r"(100-\d|YD|BX|CM\d)\S+")


class ElBadrSpider(RetailerSpider):
    name = "el-badr"
    home = "https://elbadrgroupeg.store/"
    allowed_domains = ["elbadrgroupeg.store"]
    categories = {
        Category.CPU: f"{home}cpu",
        Category.MOTHERBOARD: f"{home}?path=107_33",
    }

    def read_category(self, response, category):
        showing = SHOWING.search(" ".join(response.css(".pagination-results ::text").getall()))
        if not showing:
            raise Unreadable("The page does not say which Listings it shows.")
        first, last, total, page_count = map(int, showing.groups())
        # A page can answer for another, such as from a stale cache. The last one may be shorter.
        requested = response.meta.get("redirect_urls", [response.url])[0]
        number = int(match[1]) if (match := PAGE_NUMBER.search(requested)) else 1
        if number == page_count:
            is_requested_page = last == total and (first == 1) == (number == 1)
        else:
            is_requested_page = first == (number - 1) * (last - first + 1) + 1
        if not is_requested_page:
            raise Unreadable(f"Page {number} was requested, but it shows {showing[0]}.")

        page = CategoryPage()
        # Other parts of the page advertise Listings from any category.
        cards = response.css(".main-products .product-layout")
        if len(cards) != last - first + 1:
            page.problems.append(
                f"The page says it shows {last - first + 1} Listings, but {len(cards)} were found."
            )
        for card in cards:
            title = text_of(card, ".name a")
            try:
                page.listings.append(self._read_card(card, title))
            except Unreadable as problem:
                page.problems.append(f"{title or 'A Listing without a title'}: {problem}")

        start = self.categories[category]
        separator = "&" if "?" in start else "?"
        page.other_pages = [f"{start}{separator}page={n}" for n in range(2, page_count + 1)]
        return page

    def read_part_number(self, response, category):
        details = response.css(".product-details .product-stats")
        if not details:
            raise Unreadable("The page does not have a Listing's details.")
        if part_number := text_of(details, ".product-mpn span"):
            return part_number
        # Without an MPN, CPUs may have it as the model. Motherboards have the model's name there.
        model = text_of(details, ".product-model span")
        if category == Category.CPU and CPU_PART_NUMBER.fullmatch(model):
            return model
        return ""

    def _read_card(self, card, title):
        if not title:
            raise Unreadable("There is no title.")

        # The same Listing has several addresses, which differ only before its last part.
        address = urlsplit(card.css(".name a::attr(href)").get(""))
        slug = address.path.rstrip("/").split("/")[-1]
        if not slug or "route=" in address.query:
            raise Unreadable("There is no address that identifies it.")

        # Listings that cannot be bought are marked, and worded in several ways ("2-3 Days").
        marked_out = "out-of-stock" in card.attrib["class"].split()
        stock = text_of(card, ".stat-stock span:not(.stats-label)")
        in_stock = stock == "In Stock"
        if in_stock == marked_out:
            raise Unreadable(f"The stock is not clear. It is given as “{stock}”.")

        shown = text_of(card, ".price-normal, .price-new")
        price = PRICE.fullmatch(shown)
        if not price:
            raise Unreadable(f"The price is given as “{shown}”.")
        price_egp = Decimal(price[0].removesuffix("EGP").replace(",", "").strip())
        if price_egp <= PLACEHOLDER_PRICE:
            if in_stock:
                raise Unreadable(f"It is in stock for “{shown}”, which cannot be the price.")
            price_egp = None

        return FoundListing(
            url=f"{self.home}{slug}", title=title, price_egp=price_egp, in_stock=in_stock
        )


def text_of(selector, css):
    """The text of the first match, or "" if there is none."""
    return " ".join(selector.css(css).xpath("string()").get("").split())
