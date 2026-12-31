"""Crawls Retailers unattended, and tells the maintainer what went wrong."""

import logging

from django.conf import settings
from django.core.mail import mail_admins
from django.db import close_old_connections, connection

from .runner import CrawlReport, crawl

logger = logging.getLogger(__name__)

# A changed design can fail on every page. The admin has the rest.
MOST_FAILURES_TO_SEND = 20


def crawl_unattended(slug):
    """Crawls one Retailer without ever raising, so that others can still be crawled."""
    # An earlier crawl may have lost the database. A transaction could not survive reconnecting.
    if not connection.in_atomic_block:
        close_old_connections()
    try:
        report = crawl(slug)
    except Exception as problem:
        logger.exception("The %s crawler broke.", slug)
        reason = f"The crawler itself broke: {type(problem).__name__}: {problem}"
        report = CrawlReport(failures=[reason])
    if report.failures or not report.successful:
        report.alerted = _alert(slug, report)
    return report


def _alert(slug, report):
    """Returns whether the maintainer was told."""
    if not settings.ADMINS:
        logger.warning("Nobody was emailed about %s: MAINTAINER_EMAIL is not set.", slug)
        return False
    if report.successful:
        subject = f"Crawl of {slug} had problems"
        meaning = "Every price was read, but some Listings could not be opened for a part number."
    else:
        subject = f"Crawl of {slug} failed"
        meaning = (
            "Some prices may not have been read. Offers that were not read stay as they were, "
            "and no Listing was counted as missing."
        )
    failures = report.failures[:MOST_FAILURES_TO_SEND]
    if more := len(report.failures) - len(failures):
        failures.append(f"And {more} more, under Crawl failures in the admin.")
    try:
        mail_admins(subject, "\n\n".join([meaning, *failures]))
    except Exception:
        logger.exception("The maintainer could not be emailed about %s.", slug)
        return False
    return True
