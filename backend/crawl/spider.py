from asgiref.sync import sync_to_async
from django.db import DataError
from protego import Protego
from scrapy import Request, Spider
from scrapy.exceptions import CloseSpider, IgnoreRequest
from scrapy.spidermiddlewares.httperror import HttpError

from . import storage
from .middleware import BUSY, RetailerBusy, come_back_at
from .reading import Unreadable

# In seconds. Following a longer one would hold up the Retailers crawled next.
LONGEST_CRAWL_DELAY = 60
# A Retailer can also refuse us with pages that look ordinary, such as a challenge.
MOST_FAILED_PAGES_IN_A_ROW = 5


class RetailerSpider(Spider):
    """Crawls one Retailer's categories. Subclasses are also its PageReader.

    Category pages give the price and stock. A Listing's own page is opened only until its
    part number has been looked for once, which keeps the daily crawl short. Only so many are
    opened by each crawl, so new ones may have to wait.
    """

    def read_requested(self, response, category):
        """Returns the CategoryPage that was requested, or raises Unreadable."""
        raise NotImplementedError

    def page_addresses(self, first_page, page_count):
        """The address of every page of a category, or part of one, given its first."""
        raise NotImplementedError

    def read_part_number(self, response, category):
        """Returns "" if the page gives none, or raises Unreadable if it is not a Listing."""
        raise NotImplementedError

    def __init__(self, retailer, report, listings_to_open, **kwargs):
        super().__init__(**kwargs)
        self.retailer = retailer
        self.report = report
        self.listings_to_open = listings_to_open
        self.checked = set()
        self.failed_pages_in_a_row = 0
        # Category pages still to be read in full. While there are any, a Listing that was not
        # found may be on one of them.
        self.known_pages = {url for starts in self.categories.values() for url in starts}
        self.unread_pages = set(self.known_pages)

    @property
    def read_everything(self):
        return not self.unread_pages

    async def start(self):
        # Scrapy treats a robots.txt it could not read as permission, so it is read here first.
        # Scrapy then applies its rules to every later request.
        yield Request(
            f"{self.home}robots.txt",
            self.parse_robots,
            errback=self.robots_failed,
            meta={
                "handle_httpstatus_list": [404, 410],
                # A second robots.txt request would wait forever for the first one to finish.
                "dont_retry": True,
                "dont_redirect": True,
            },
        )

    async def parse_robots(self, response):
        if response.status == 200:
            if response.body.lstrip().startswith(b"<"):
                # Read as robots.txt, a web page would seem to allow everything.
                await self._record_failure(response.url, "A web page was served instead.")
                raise CloseSpider("robots_unreadable")
            await self._follow_crawl_delay(response)
        for category, starts in self.categories.items():
            for start in starts:
                yield self._category_request(start, category, start)

    async def robots_failed(self, failure):
        await self._record_failure(failure.request.url, describe(failure))
        await self._remember_if_busy(failure)
        raise CloseSpider("robots_unreadable")

    async def parse_category(self, response, category, first_page, page_url):
        try:
            page = self.read_requested(response, category)
        except Exception as problem:
            await self._not_understood(response, problem)
            return
        self.failed_pages_in_a_row = 0
        understood = not page.problems
        for problem in page.problems:
            await self._record_failure(response.url, problem)
        for url in self.page_addresses(first_page, page.page_count):
            if url in self.known_pages:
                continue
            self.known_pages.add(url)
            self.unread_pages.add(url)
            yield self._category_request(url, category, first_page)
        for found in page.listings:
            # Listings can move to a later page while we crawl, and so be seen twice.
            if found.url in self.checked:
                continue
            self.checked.add(found.url)
            try:
                listing = await sync_to_async(storage.store_check)(self.retailer, category, found)
            except DataError as problem:
                await self._record_failure(response.url, f"{found.title}: {problem}")
                understood = False
                continue
            self.report.checked += 1
            if listing.details_read_at is None and self.listings_to_open > 0:
                self.listings_to_open -= 1
                yield Request(
                    listing.url,
                    self.parse_listing,
                    errback=self.page_failed,
                    cb_kwargs={"listing": listing},
                    # Prices first: they matter more if the crawl is cut short.
                    # Each retry lowers a category page's priority by 1, so this is far below.
                    priority=-100,
                )
        if understood:
            self.unread_pages.discard(page_url)

    async def parse_listing(self, response, listing):
        try:
            part_number = self.read_part_number(response, listing.category)
            await sync_to_async(storage.store_part_number)(listing, part_number)
        except Exception as problem:
            await self._not_understood(response, problem)
        else:
            self.failed_pages_in_a_row = 0

    async def page_failed(self, failure):
        if failure.check(RetailerBusy):
            return
        await self._record_failure(failure.request.url, describe(failure))
        if await self._remember_if_busy(failure):
            raise CloseSpider("retailer_busy")
        self._count_failed_page()

    async def _remember_if_busy(self, failure):
        """Returns whether the Retailer is busy, and stores when it asks us to come back."""
        if not failure.check(HttpError) or failure.value.response.status not in BUSY:
            return False
        if busy_until := come_back_at(failure.value.response):
            await sync_to_async(storage.store_busy_until)(self.retailer, busy_until)
        return True

    def _category_request(self, url, category, first_page):
        return Request(
            url,
            self.parse_category,
            errback=self.page_failed,
            cb_kwargs={"category": category, "first_page": first_page, "page_url": url},
        )

    async def _follow_crawl_delay(self, response):
        rules = Protego.parse(response.body.decode(errors="replace"))
        # Scrapy obeys the rules in robots.txt, but not its crawl delay.
        delay = rules.crawl_delay(self.settings["ROBOTSTXT_USER_AGENT"]) or 0
        if delay > LONGEST_CRAWL_DELAY:
            await self._record_failure(
                response.url, f"It asks for {delay} seconds between pages, which is too slow."
            )
            raise CloseSpider("crawl_delay_too_long")
        slot = self.crawler.engine.downloader.slots[response.meta["download_slot"]]
        slot.delay = max(slot.delay, delay)

    async def _not_understood(self, response, problem):
        if isinstance(problem, Unreadable):
            reason = str(problem)
        else:
            self.logger.error("Could not read %s", response.url, exc_info=problem)
            reason = f"The page could not be understood: {type(problem).__name__}: {problem}"
        await self._record_failure(response.url, reason)
        self._count_failed_page()

    def _count_failed_page(self):
        self.failed_pages_in_a_row += 1
        if self.failed_pages_in_a_row >= MOST_FAILED_PAGES_IN_A_ROW:
            raise CloseSpider("too_many_failures")

    async def _record_failure(self, url, reason):
        self.report.failures.append(f"{url}\n{reason}")
        await sync_to_async(storage.store_failure)(self.retailer, url, reason)


def describe(failure):
    if failure.check(HttpError):
        return f"The Retailer answered with HTTP {failure.value.response.status}."
    if failure.check(IgnoreRequest):
        return f"Not requested: {failure.getErrorMessage()}"
    return f"The page could not be loaded: {failure.type.__name__}: {failure.getErrorMessage()}"
