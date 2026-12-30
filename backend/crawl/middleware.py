from scrapy.exceptions import IgnoreRequest

# How a Retailer asks us to come back later.
BUSY = {429, 503}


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
