from django.core.management.base import BaseCommand, CommandError
from scrapy.utils.log import configure_logging

from crawl.runner import SPIDERS, crawl


class Command(BaseCommand):
    help = "Collects a Retailer's Listings, with their prices and stock."

    def add_arguments(self, parser):
        parser.add_argument("retailer", choices=sorted(SPIDERS))

    def handle(self, *args, retailer, **options):
        configure_logging({"LOG_LEVEL": "INFO"})
        report = crawl(retailer)
        summary = f"Checked {report.checked} Listings, with {report.failures} failures."
        if not report.checked:
            raise CommandError(summary)
        self.stdout.write(summary)
