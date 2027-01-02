from django.core.management.base import BaseCommand, CommandError
from scrapy.utils.log import configure_logging

from crawl.daily import crawl_unattended
from crawl.runner import SPIDERS


class Command(BaseCommand):
    help = "Collects Retailers' Listings, with their prices and stock. Run it once a night."

    def add_arguments(self, parser):
        parser.add_argument(
            "retailers",
            nargs="*",
            metavar="retailer",
            choices=sorted(SPIDERS),
            help=f"Any of: {', '.join(sorted(SPIDERS))}. Without one, all are crawled.",
        )

    def handle(self, *args, retailers, **options):
        configure_logging({"LOG_LEVEL": "INFO"})
        problems = []
        for slug in retailers or sorted(SPIDERS):
            report = crawl_unattended(slug)
            self.stdout.write(
                f"{slug}: checked {report.checked} Listings in {report.took}, "
                f"with {len(report.failures)} failures."
            )
            if not report.successful:
                problems.append(f"The crawl of {slug} failed.")
            if report.alerted is False:
                problems.append(f"The maintainer was not told about {slug}.")
        if problems:
            raise CommandError(" ".join(problems))
