from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower


class Socket(models.Model):
    """A CPU socket. Kept as data so that supporting a new one needs no code change."""

    name = models.CharField(max_length=20, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Category(models.TextChoices):
    CPU = "cpu", "CPU"
    MOTHERBOARD = "motherboard", "Motherboard"


class FormFactor(models.TextChoices):
    E_ATX = "E-ATX", "E-ATX"
    ATX = "ATX", "ATX"
    MICRO_ATX = "Micro-ATX", "Micro-ATX"
    MINI_ITX = "Mini-ITX", "Mini-ITX"


class MemoryType(models.TextChoices):
    DDR4 = "DDR4", "DDR4"
    DDR5 = "DDR5", "DDR5"


class Product(models.Model):
    """What every category has in common. Each category's specs live in a subclass.

    Subclasses set CATEGORY. Create Products through a subclass, never directly.
    """

    category = models.CharField(max_length=20, choices=Category, editable=False)
    manufacturer = models.CharField(max_length=100)
    name = models.CharField(
        max_length=200, help_text="Without the manufacturer, such as “Ryzen 5 7600”."
    )
    part_number = models.CharField("manufacturer part number", max_length=100)
    spec_sources = models.TextField(
        "where the specs came from", blank=True, help_text="Links or notes, one per line."
    )

    class Meta:
        ordering = ["manufacturer", "name", "part_number"]
        constraints = [
            models.UniqueConstraint(
                Lower("manufacturer"),
                Lower("part_number"),
                name="unique_part_number_per_manufacturer",
                violation_error_message="A Product with this part number already exists.",
            )
        ]

    def __str__(self):
        return f"{self.manufacturer} {self.name} ({self.part_number})"

    def save(self, *args, **kwargs):
        # A row loaded as a plain Product already knows its category.
        self.category = getattr(self, "CATEGORY", self.category)
        super().save(*args, **kwargs)


def known_or_missing(field_class, *args, **kwargs):
    """A spec that may be missing.

    Null means nobody has confirmed the value, which is not the same as zero or "no".
    """
    return field_class(*args, null=True, blank=True, **kwargs)


def positive_number(*args, **kwargs):
    """A spec for which zero is always a typing mistake."""
    return known_or_missing(
        models.PositiveIntegerField, *args, validators=[MinValueValidator(1)], **kwargs
    )


class Cpu(Product):
    CATEGORY = Category.CPU

    socket = known_or_missing(models.ForeignKey, Socket, on_delete=models.PROTECT)
    cores = positive_number()
    threads = positive_number()
    base_clock_mhz = positive_number("base clock (MHz)")
    boost_clock_mhz = positive_number("boost clock (MHz)")
    tdp_watts = positive_number("TDP (W)")
    integrated_graphics = known_or_missing(models.BooleanField)
    cooler_included = known_or_missing(models.BooleanField)

    class Meta:
        verbose_name = "CPU"


class Motherboard(Product):
    CATEGORY = Category.MOTHERBOARD

    socket = known_or_missing(models.ForeignKey, Socket, on_delete=models.PROTECT)
    motherboard_chipset = known_or_missing(
        models.CharField, max_length=20, help_text="Such as “B650”."
    )
    form_factor = known_or_missing(models.CharField, max_length=20, choices=FormFactor)
    memory_type = known_or_missing(models.CharField, max_length=10, choices=MemoryType)
    memory_slots = positive_number()
    max_memory_gb = positive_number("maximum memory (GB)")
    m2_slots = known_or_missing(models.PositiveIntegerField, "M.2 slots")
    sata_ports = known_or_missing(models.PositiveIntegerField, "SATA ports")


class Retailer(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True, help_text="Names the Retailer in the crawl command.")
    website = models.URLField()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ListingQuerySet(models.QuerySet):
    def with_latest_check(self):
        """Adds the price, stock and time of each Listing's most recent check."""
        latest = PriceCheck.objects.filter(listing=models.OuterRef("pk")).order_by(
            "-checked_at", "-pk"
        )
        return self.annotate(
            price_egp=models.Subquery(latest.values("price_egp")[:1]),
            in_stock=models.Subquery(latest.values("in_stock")[:1]),
            last_checked_at=models.Subquery(latest.values("checked_at")[:1]),
        )


class Listing(models.Model):
    """A Retailer's page for something it sells, exactly as found.

    Price and stock belong to its price checks, so that earlier ones are kept.
    """

    retailer = models.ForeignKey(Retailer, on_delete=models.PROTECT, related_name="listings")
    url = models.URLField("URL", max_length=500)
    title = models.CharField(max_length=500)
    category = models.CharField(max_length=20, choices=Category)
    part_number = models.CharField(
        max_length=200, blank=True, help_text="As the Retailer gives it, which may be wrong."
    )
    details_read_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the Listing's own page was last read for its part number.",
    )
    first_seen_at = models.DateTimeField(auto_now_add=True)

    objects = ListingQuerySet.as_manager()

    class Meta:
        ordering = ["retailer", "title"]
        constraints = [
            models.UniqueConstraint(fields=["retailer", "url"], name="unique_url_per_retailer")
        ]

    def __str__(self):
        return self.title


class PriceCheck(models.Model):
    """What a Listing's price and stock were at one time. Never changed afterwards."""

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="price_checks")
    price_egp = known_or_missing(
        models.DecimalField,
        "price (EGP)",
        max_digits=10,
        decimal_places=2,
        help_text="Missing when an out-of-stock Listing shows no real price.",
    )
    in_stock = models.BooleanField()
    checked_at = models.DateTimeField()

    class Meta:
        ordering = ["-checked_at", "-pk"]
        indexes = [models.Index(fields=["listing", "-checked_at"])]

    def __str__(self):
        stock = "in stock" if self.in_stock else "out of stock"
        return f"{self.price_egp or 'no price'}, {stock}"


class CrawlFailure(models.Model):
    """A page, or part of one, that a crawl could not read or understand."""

    retailer = models.ForeignKey(Retailer, on_delete=models.CASCADE, related_name="crawl_failures")
    url = models.URLField("URL", max_length=2000)
    reason = models.TextField()
    failed_at = models.DateTimeField()

    class Meta:
        ordering = ["-failed_at", "-pk"]

    def __str__(self):
        return f"{self.url}: {self.reason}"
