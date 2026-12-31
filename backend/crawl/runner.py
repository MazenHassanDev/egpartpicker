from dataclasses import dataclass

from asgiref.sync import async_to_sync
from scrapy.crawler import AsyncCrawlerRunner

from catalog.models import Retailer

from .el_badr import ElBadrSpider
from .middleware import BUSY

SPIDERS = {spider.name: spider for spider in [ElBadrSpider]}

SETTINGS = {
    "USER_AGENT": "Mozilla/5.0 (compatible; pc-price-crawler)",
    "ROBOTSTXT_USER_AGENT": "pc-price-crawler",
    "ROBOTSTXT_OBEY": True,
    # One request at a time, this many seconds apart or more if robots.txt asks for it.
    "DOWNLOAD_DELAY": 5,
    "DOWNLOAD_DELAY_JITTER": 0,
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
    failures: int = 0


def crawl(slug, **settings):
    """Crawls one Retailer and stores what it finds."""
    retailer = Retailer.objects.get(slug=slug)
    report = CrawlReport()
    runner = AsyncCrawlerRunner(SETTINGS | settings)
    crawler = runner.create_crawler(SPIDERS[slug])
    async_to_sync(_run)(runner, crawler, retailer=retailer, report=report)
    if errors := crawler.stats.get_value("spider_exceptions/count"):
        raise RuntimeError(f"The {retailer} crawler itself failed {errors} times; see the log.")
    return report


async def _run(runner, crawler, **arguments):
    await runner.crawl(crawler, **arguments)
