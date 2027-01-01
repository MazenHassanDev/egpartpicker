import time
from dataclasses import dataclass, field
from datetime import timedelta

from asgiref.sync import async_to_sync
from django.conf import settings
from django.utils import timezone
from django.utils.formats import date_format
from scrapy.crawler import AsyncCrawlerRunner

from catalog.matching import match_automatically
from catalog.models import Retailer

from . import storage
from .el_badr import ElBadrSpider
from .middleware import BUSY

SPIDERS = {spider.name: spider for spider in [ElBadrSpider]}

SETTINGS = {
    "USER_AGENT": "Mozilla/5.0 (compatible; pc-price-crawler)",
    "ROBOTSTXT_USER_AGENT": "pc-price-crawler",
    "ROBOTSTXT_OBEY": True,
    # One request at a time, this many seconds apart or more if robots.txt asks for it.
    "DOWNLOAD_DELAY": 10,
    "DOWNLOAD_DELAY_JITTER": 0,
    # In seconds. A Retailer that answers very slowly must not hold up the others all day.
    "CLOSESPIDER_TIMEOUT": 6 * 60 * 60,
    "CONCURRENT_REQUESTS": 1,
    "CONCURRENT_REQUESTS_PER_DOMAIN": 1,
    # A Retailer that is busy is left alone instead.
    "RETRY_HTTP_CODES": sorted({408, 429, 500, 502, 503, 504, 521, 522, 524} - BUSY),
    # Close to the network, so that it sees each response before the next request is sent.
    "DOWNLOADER_MIDDLEWARES": {"crawl.middleware.LeaveBusyRetailerAlone": 950},
    # Without Twisted's reactor, a crawl is an ordinary coroutine. It can then run more than once
    # in a process, and use Django's database connection.
    "TWISTED_REACTOR_ENABLED": False,
    "REMOTE_CONTROL_ENABLED": False,
}


@dataclass
class CrawlReport:
    checked: int = 0
    # In whole seconds.
    took: timedelta = timedelta()
    # What went wrong each time, with the address if there is one.
    failures: list[str] = field(default_factory=list)
    # Whether every category page was read in full, so that what was not found is missing.
    successful: bool = False
    # Whether the maintainer was told of a problem. None when there was none to tell.
    alerted: bool | None = None


def crawl(slug, **overrides):
    """Crawls one Retailer and stores what it finds."""
    retailer = Retailer.objects.get(slug=slug)
    report = CrawlReport()
    if retailer.busy_until and retailer.busy_until > timezone.now():
        until = date_format(timezone.localtime(retailer.busy_until), "DATETIME_FORMAT")
        reason = f"Not crawled: the Retailer was busy, and asked us to come back after {until}."
        return _not_crawled(retailer, report, reason)
    if not storage.store_crawl_started(retailer):
        hours = settings.HOURS_BETWEEN_CRAWLS
        reason = f"Not crawled: too soon, as the last crawl started less than {hours} hours ago."
        return _not_crawled(retailer, report, reason)
    runner = AsyncCrawlerRunner(SETTINGS | overrides)
    crawler = runner.create_crawler(SPIDERS[slug])
    started = time.monotonic()
    async_to_sync(_run)(
        runner,
        crawler,
        retailer=retailer,
        report=report,
        listings_to_open=settings.LISTINGS_OPENED_PER_CRAWL,
    )
    report.took = timedelta(seconds=round(time.monotonic() - started))
    # Even if the crawl failed, because what it did read is stored.
    match_automatically()
    if errors := crawler.stats.get_value("spider_exceptions/count"):
        raise RuntimeError(f"The {retailer} crawler itself failed {errors} times; see the log.")
    report.successful = crawler.spider.read_everything
    if not report.successful and not report.failures:
        # Nothing went wrong with a page itself: it led to another, or time ran out.
        for url in sorted(crawler.spider.unread_pages):
            reason = "The page was never read."
            report.failures.append(f"{url}\n{reason}")
            storage.store_failure(retailer, url, reason)
    if report.successful:
        storage.store_successful_crawl(retailer, crawler.spider.checked, report.took)
    return report


def _not_crawled(retailer, report, reason):
    report.failures.append(f"{retailer.website}\n{reason}")
    storage.store_failure(retailer, retailer.website, reason)
    return report


async def _run(runner, crawler, **arguments):
    await runner.crawl(crawler, **arguments)
