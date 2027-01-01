import re
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

from catalog.models import Category

from .reading import CategoryPage, FoundListing, PageReader, Unreadable
from .spider import RetailerSpider

# Shown instead of a price on some Listings that are out of stock.
PLACEHOLDER_PRICE = 1
SHOWING = re.compile(r"Showing (\d+) to (\d+) of (\d+) \((\d+) Pages\)")
PAGE_NUMBER = re.compile(r"[?&]page=(\d+)")
PRICE = re.compile(r"(\d{1,3}(?:,\d{3})*|\d+)(\.\d+)?\s*EGP")
# How AMD and Intel part numbers start, unlike model names such as "i5-14400".
CPU_PART_NUMBER = re.compile(r"(100-\d|YD|BX|CM\d)\S+")
# What the address of a whole category can have. Anything else in it is a filter.
UNFILTERED = {"route", "path", "language", "sort", "order", "limit", "page"}


class ElBadrReader(PageReader):
    home = "https://elbadrgroupeg.store/"
    # El Badr keeps laptops, monitors, accessories and bundles in categories of their own.
    categories = {
        Category.CPU: [f"{home}cpu"],
        Category.MOTHERBOARD: [f"{home}?path=107_33"],
        Category.MEMORY: [f"{home}?path=18"],
        Category.GRAPHICS_CARD: [f"{home}?path=24"],
        # Storage, then Hard, SSD and Internal, as each has drives that others leave out.
        # External is not crawled, because external drives are not PC parts.
        Category.STORAGE: [
            f"{home}?path=108",
            f"{home}?path=108_34",
            f"{home}?path=108_34_78",
            f"{home}?path=108_34_76",
        ],
        Category.POWER_SUPPLY: [f"{home}?path=57"],
        Category.CASE: [f"{home}?path=25"],
        Category.COOLER: [f"{home}?path=62"],
    }
    # How a saved page names its own category.
    category_classes = {
        Category.CPU: "category-20",
        Category.MOTHERBOARD: "category-33",
        Category.MEMORY: "category-18",
        Category.GRAPHICS_CARD: "category-24",
        Category.STORAGE: "category-108",
        Category.POWER_SUPPLY: "category-57",
        Category.CASE: "category-25",
        Category.COOLER: "category-62",
    }
    # Subcategories with Listings that the page of their category leaves out.
    subcategory_classes = {
        Category.STORAGE: {
            "Hard": "category-34",
            "SSD": "category-78",
            "Internal": "category-76",
            "External": "category-77",
        },
    }

    def read_category(self, response, category):
        showing = SHOWING.search(" ".join(response.css(".pagination-results ::text").getall()))
        if not showing:
            raise Unreadable("The page does not say which Listings it shows.")
        first, last, total, page_count = map(int, showing.groups())
        number, page_size = place(first, last, total, page_count)
        if not number:
            raise Unreadable(f"It is not clear which page this is. It shows {showing[0]}.")

        page = CategoryPage(number, page_count, page_size, total)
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

        return page

    def saved_category(self, response):
        classes = response.css("html").attrib.get("class", "").split()
        named = [
            (category, part)
            for category in self.category_classes
            for part, name in self._parts(category).items()
            if name in classes
        ]
        if len(named) != 1:
            raise Unreadable("It is not a page of a category that can be uploaded.")
        [(category, part)] = named
        # The links to other pages, sizes and orders repeat the filters in use.
        links = response.css(
            ".pagination a::attr(href), #input-sort option::attr(value), "
            "#input-limit option::attr(value)"
        ).getall()
        in_links = {name for link in links for name in parse_qs(urlsplit(link).query)}
        if in_links - UNFILTERED or response.css(".module-filter input[checked]"):
            raise Unreadable(
                f"It is filtered, so it does not show the whole {category.label} category."
            )
        return category, part

    def category_parts(self, category):
        return list(self._parts(category))

    def _parts(self, category):
        """How a page names each part of the category."""
        main = {"": self.category_classes[category]}
        return main | self.subcategory_classes.get(category, {})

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


class ElBadrSpider(ElBadrReader, RetailerSpider):
    name = "el-badr"
    allowed_domains = ["elbadrgroupeg.store"]

    def read_requested(self, response, category):
        classes = response.css("html").attrib.get("class", "").split()
        if not set(classes) & set(self._parts(category).values()):
            raise Unreadable(f"It is not a page of the {category.label} category.")
        page = self.read_category(response, category)
        # A page can answer for another, such as from a stale cache.
        requested = response.meta.get("redirect_urls", [response.url])[0]
        number = int(match[1]) if (match := PAGE_NUMBER.search(requested)) else 1
        if page.number != number:
            raise Unreadable(f"Page {number} was requested, but it shows page {page.number}.")
        return page

    def page_addresses(self, first_page, page_count):
        separator = "&" if "?" in first_page else "?"
        return [first_page, *(f"{first_page}{separator}page={n}" for n in range(2, page_count + 1))]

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


def place(first, last, total, page_count):
    """Which page shows these Listings, and how many each page shows. (None, None) if unclear."""
    if not 1 <= first <= last <= total:
        return None, None
    if last < total:
        size = last - first + 1
    elif page_count > 1:
        # The last page may be shorter, so the ones before it tell.
        size = (first - 1) // (page_count - 1)
    else:
        size = total
    if not size or (first - 1) % size or -(-total // size) != page_count:
        return None, None
    return (first - 1) // size + 1, size


def text_of(selector, css):
    """The text of the first match, or "" if there is none."""
    return " ".join(selector.css(css).xpath("string()").get("").split())
