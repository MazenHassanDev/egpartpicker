"""Stands in for a Retailer's website, so that a crawl never leaves the computer."""

import time
from pathlib import Path

from scrapy.core.downloader.handlers.base import BaseDownloadHandler
from scrapy.http import Headers
from scrapy.responsetypes import responsetypes

from crawl.runner import crawl

PAGES = Path(__file__).parent / "pages"


def served_by(*sites):
    """Crawler settings that answer every request from these sites."""

    class SavedPages(BaseDownloadHandler):
        async def download_request(self, request):
            [site] = [site for site in sites if request.url.startswith(site.home)]
            return site.respond(request)

    return {"DOWNLOAD_HANDLERS": {"https": SavedPages, "http": SavedPages}}


class RetailerSite:
    def __init__(self, slug, home, robots="User-agent: *\nDisallow:\n"):
        self.slug = slug
        self.home = home
        self.pages = {}
        self.requests = []
        self.serve("robots.txt", robots, content_type="text/plain")

    def serve(self, path, body="", status=200, headers=None, content_type="text/html"):
        headers = {"Content-Type": f"{content_type}; charset=utf-8"} | (headers or {})
        self.pages[self.home + path] = (status, body, headers)

    def serve_saved(self, path, file, replace=None):
        """Serves a saved page, with some of its text replaced."""
        body = (PAGES / file).read_text()
        for old, new in (replace or {}).items():
            assert old in body, f"{old!r} is not in {file}"
            body = body.replace(old, new)
        self.serve(path, body)

    def disconnect(self, path):
        self.pages[self.home + path] = None

    def crawl(self, minimum_delay=0):
        self.requests = []
        return crawl(self.slug, DOWNLOAD_DELAY=minimum_delay, **served_by(self))

    @property
    def requested(self):
        return [url.removeprefix(self.home) for url, _ in self.requests]

    @property
    def shortest_wait(self):
        times = [when for _, when in self.requests]
        return min(later - earlier for earlier, later in zip(times, times[1:], strict=False))

    def respond(self, request):
        self.requests.append((request.url, time.monotonic()))
        page = self.pages.get(request.url, (404, "Not found", {}))
        if page is None:
            raise ConnectionError("The connection was lost")
        status, body, headers = page
        headers, body = Headers(headers), body.encode()
        # Chosen by content, as it is for a real response.
        kind = responsetypes.from_args(headers=headers, url=request.url, body=body)
        return kind(request.url, status=status, headers=headers, body=body)
