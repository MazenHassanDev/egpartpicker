from datetime import UTC, timedelta
from email.utils import parsedate_to_datetime

from django.utils import timezone
from scrapy.exceptions import IgnoreRequest

# How a Retailer asks us to come back later, or refuses us.
BUSY = {403, 429, 503}
# A longer wait is more likely a mistake than a request.
LONGEST_WAIT = timedelta(days=30)


class RetailerBusy(IgnoreRequest):
    """Not requested, because the Retailer had already asked us to come back later."""


class LeaveBusyRetailerAlone:
    """Sends nothing more once a Retailer says it is busy.

    By the time the spider hears about it, Scrapy has already lined up the next request.
    """

    def __init__(self):
        self.busy = False

    def process_request(self, request):
        if self.busy:
            raise RetailerBusy("The Retailer is busy.")

    def process_response(self, request, response):
        self.busy = self.busy or response.status in BUSY
        return response


def come_back_at(response):
    """When a busy Retailer asks us to come back, or None if it does not say."""
    asked = response.headers.get("Retry-After", b"").decode(errors="replace").strip()
    now = timezone.now()
    if asked.isascii() and asked.isdigit():
        # Compared as numbers, because a timedelta cannot hold every one.
        wait = timedelta(seconds=min(int(asked[:20]), int(LONGEST_WAIT.total_seconds())))
    else:
        try:
            when = parsedate_to_datetime(asked)
        except ValueError:
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        wait = min(when - now, LONGEST_WAIT)
    return now + wait if wait > timedelta() else None
