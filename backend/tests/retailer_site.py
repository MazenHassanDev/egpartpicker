"""Stands in for a Retailer's website, so that a crawl never leaves the computer."""

import time
from pathlib import Path

from scrapy.core.downloader.handlers.base import BaseDownloadHandler
from scrapy.http import HtmlResponse, TextResponse

from crawl.runner import crawl

PAGES = Path(__file__).parent / "pages"


class RetailerSite:
    def __init__(self, slug, home, robots="User-agent: *\nDisallow:\n"):
        self.slug = slug
        self.home = home
        self.pages = {}
        self.requests = []
        self.serve("robots.txt", robots)

    def serve(self, path, body="", status=200, headers=None):
        self.pages[self.home + path] = (status, body, headers or {})

    def serve_saved(self, path, file, **replacements):
        """Serves a saved page, with some of its text replaced."""
        body = (PAGES / file).read_text()
        for old, new in replacements.pop("replace", {}).items():
            assert old in body, f"{old!r} is not in {file}"
            body = body.replace(old, new)
        self.serve(path, body)

    def disconnect(self, path):
        self.pages[self.home + path] = None

    def crawl(self, minimum_delay=0):
        self.requests = []
        site = self

        class SavedPages(BaseDownloadHandler):
            async def download_request(self, request):
                return site._respond(request)

        return crawl(
            self.slug,
            DOWNLOAD_DELAY=minimum_delay,
            DOWNLOAD_HANDLERS={"https": SavedPages, "http": SavedPages},
        )

    @property
    def requested(self):
        return [url.removeprefix(self.home) for url, _ in self.requests]

    @property
    def shortest_wait(self):
        times = [when for _, when in self.requests]
        return min(later - earlier for earlier, later in zip(times, times[1:], strict=False))

    def _respond(self, request):
        self.requests.append((request.url, time.monotonic()))
        page = self.pages.get(request.url, (404, "Not found", {}))
        if page is None:
            raise ConnectionError("The connection was lost")
        status, body, headers = page
        kind = TextResponse if request.url.endswith("robots.txt") else HtmlResponse
        return kind(request.url, status=status, headers=headers, body=body, encoding="utf-8")
