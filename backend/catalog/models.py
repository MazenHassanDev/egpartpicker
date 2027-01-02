from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models.functions import Lower
from django.utils.crypto import get_random_string

from compatibility import BiosSupportLevel as EngineLevel
from compatibility import CoolerType as EngineCoolerType
from compatibility import FormFactor as EngineFormFactor
from compatibility import StorageConnection as EngineConnection


class Socket(models.Model):
    """A CPU socket. Kept as data so that supporting a new one needs no code change."""

    name = models.CharField(max_length=20, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class CpuGeneration(models.Model):
    """CPUs that a motherboard starts supporting with the same BIOS version."""

    name = models.CharField(
        max_length=50,
        unique=True,
        help_text="CPUs that motherboards support from the same BIOS version, such as "
        "“Ryzen 7000”. Split a generation if some of its CPUs need a newer version.",
    )

    class Meta:
        verbose_name = "CPU generation"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Chipset(models.Model):
    """The graphics chip that several graphics cards share."""

    name = models.CharField(
        max_length=50,
        unique=True,
        help_text="Without the manufacturer, such as “RTX 5070”. Not a motherboard chipset.",
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Category(models.TextChoices):
    CPU = "cpu", "CPU"
    MOTHERBOARD = "motherboard", "Motherboard"
    MEMORY = "memory", "Memory"
    GRAPHICS_CARD = "graphics_card", "Graphics card"
    STORAGE = "storage", "Storage"
    POWER_SUPPLY = "power_supply", "Power supply"
    CASE = "case", "Case"
    COOLER = "cooler", "Cooler"


class FormFactor(models.TextChoices):
    E_ATX = EngineFormFactor.E_ATX, "E-ATX"
    ATX = EngineFormFactor.ATX, "ATX"
    MICRO_ATX = EngineFormFactor.MICRO_ATX, "Micro-ATX"
    MINI_ITX = EngineFormFactor.MINI_ITX, "Mini-ITX"


class MemoryType(models.TextChoices):
    DDR4 = "DDR4", "DDR4"
    DDR5 = "DDR5", "DDR5"


class StorageType(models.TextChoices):
    SSD = "SSD", "SSD"
    HDD = "HDD", "Hard drive"


class StorageConnection(models.TextChoices):
    M2 = EngineConnection.M2, "M.2 (NVMe)"
    M2_SATA = EngineConnection.M2_SATA, "M.2 (SATA)"
    SATA = EngineConnection.SATA, "SATA cable"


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
    generation = known_or_missing(
        models.ForeignKey, CpuGeneration, on_delete=models.PROTECT, verbose_name="CPU generation"
    )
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


class Memory(Product):
    """A memory kit. Its Product is the whole kit, so another number of modules is another one."""

    CATEGORY = Category.MEMORY

    memory_type = known_or_missing(models.CharField, max_length=10, choices=MemoryType)
    modules = positive_number("number of modules")
    capacity_gb = positive_number(
        "capacity (GB)", help_text="Of the whole kit, such as 32 for two modules of 16 GB."
    )
    speed_mts = positive_number("speed (MT/s)", help_text="Such as 6000 for DDR5-6000.")
    cas_latency = positive_number("CAS latency", help_text="Such as 30 for CL30.")

    class Meta:
        verbose_name = "memory kit"


class GraphicsCard(Product):
    CATEGORY = Category.GRAPHICS_CARD

    chipset = known_or_missing(
        models.ForeignKey, Chipset, on_delete=models.PROTECT, related_name="+"
    )
    memory_gb = positive_number("memory (GB)")
    length_mm = positive_number("length (mm)", help_text="Round a fraction up.")
    power_watts = positive_number(
        "power draw (W)",
        help_text="Of the whole card, often called board power. "
        "Not the power supply that its manufacturer recommends.",
    )

    class Meta:
        verbose_name = "graphics card"


class Storage(Product):
    CATEGORY = Category.STORAGE

    storage_type = known_or_missing(models.CharField, "type", max_length=10, choices=StorageType)
    connection = known_or_missing(
        models.CharField,
        max_length=10,
        choices=StorageConnection,
        help_text="How the drive attaches to the motherboard. An M.2 drive can use NVMe or SATA.",
    )
    capacity_gb = positive_number("capacity (GB)", help_text="Such as 1000 for 1 TB.")

    class Meta:
        verbose_name = "storage drive"


class PowerSupply(Product):
    CATEGORY = Category.POWER_SUPPLY

    capacity_watts = positive_number("wattage (W)", help_text="Such as 750.")

    class Meta:
        verbose_name = "power supply"
        verbose_name_plural = "power supplies"


class BiosSupportLevel(models.TextChoices):
    ANY_VERSION = EngineLevel.ANY_VERSION, "Works with every BIOS version"
    NEWER_VERSION = EngineLevel.NEWER_VERSION, "Needs a newer BIOS version"
    NEVER = EngineLevel.NEVER, "Never works"


class BiosSupport(models.Model):
    """Whether a motherboard's BIOS supports a CPU generation. Without a record, it is not known."""

    motherboard = models.ForeignKey(
        Motherboard, on_delete=models.CASCADE, related_name="bios_support"
    )
    generation = models.ForeignKey(
        CpuGeneration, on_delete=models.PROTECT, verbose_name="CPU generation"
    )
    level = models.CharField("support", max_length=20, choices=BiosSupportLevel)
    minimum_version = known_or_missing(
        models.CharField,
        "minimum BIOS version",
        max_length=50,
        help_text="Only when a newer version is needed. Leave blank if you cannot confirm it.",
    )

    class Meta:
        verbose_name = "BIOS support"
        verbose_name_plural = "BIOS support"
        ordering = ["generation__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["motherboard", "generation"], name="bios_support_once_per_generation"
            ),
            models.CheckConstraint(
                condition=models.Q(level=EngineLevel.NEWER_VERSION.value)
                | models.Q(minimum_version__isnull=True),
                name="minimum_bios_version_only_when_needed",
                violation_error_message="Give a minimum version only when a newer one is needed.",
            ),
        ]

    def __str__(self):
        return f"{self.generation}: {self.get_level_display()}"


class Radiator120(models.IntegerChoices):
    """Lengths of radiators for 120 mm fans."""

    MM_120 = 120, "120 mm"
    MM_240 = 240, "240 mm"
    MM_360 = 360, "360 mm"
    MM_480 = 480, "480 mm"


class Radiator140(models.IntegerChoices):
    """Lengths of radiators for 140 mm fans."""

    MM_140 = 140, "140 mm"
    MM_280 = 280, "280 mm"
    MM_420 = 420, "420 mm"


NO_RADIATOR = (0, "None fits")
LARGEST_RADIATOR_HELP = (
    "In any position. Choose “None fits” only if the case is known to hold none."
)


class Case(Product):
    CATEGORY = Category.CASE

    largest_motherboard = known_or_missing(
        models.CharField,
        max_length=20,
        choices=FormFactor,
        help_text="Smaller motherboards are taken to fit as well.",
    )
    max_cooler_height_mm = positive_number(
        "maximum cooler height (mm)", help_text="Round a fraction down."
    )
    max_graphics_card_mm = positive_number(
        "maximum graphics card length (mm)",
        help_text="With the fans the case comes with, but no radiator at the front. "
        "Round a fraction down.",
    )
    # Two specs, because a place for a 360 mm radiator is too narrow for a 280 mm one.
    max_radiator_120_mm = known_or_missing(
        models.PositiveIntegerField,
        "largest radiator with 120 mm fans",
        choices=[NO_RADIATOR, *Radiator120.choices],
        help_text=LARGEST_RADIATOR_HELP,
    )
    max_radiator_140_mm = known_or_missing(
        models.PositiveIntegerField,
        "largest radiator with 140 mm fans",
        choices=[NO_RADIATOR, *Radiator140.choices],
        help_text=LARGEST_RADIATOR_HELP,
    )


class CoolerType(models.TextChoices):
    AIR = EngineCoolerType.AIR, "Air"
    LIQUID = EngineCoolerType.LIQUID, "All-in-one liquid"


class Cooler(Product):
    CATEGORY = Category.COOLER

    cooler_type = known_or_missing(models.CharField, "type", max_length=10, choices=CoolerType)
    # With none, the supported sockets are not known.
    sockets = models.ManyToManyField(
        Socket,
        blank=True,
        related_name="+",
        verbose_name="supported sockets",
        help_text="Tick every one the cooler supports, or none if you cannot confirm them. "
        "Once any is ticked, the others count as not supported.",
    )
    height_mm = positive_number(
        "height (mm)", help_text="Only for an air cooler. Round a fraction up."
    )
    radiator_mm = known_or_missing(
        models.PositiveIntegerField,
        "radiator size",
        choices=sorted(Radiator120.choices + Radiator140.choices),
        help_text="Only for a liquid cooler.",
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cooler_type=EngineCoolerType.AIR.value)
                | models.Q(height_mm__isnull=True),
                name="height_only_for_air_coolers",
                violation_error_message="Give a height only for an air cooler.",
            ),
            models.CheckConstraint(
                condition=models.Q(cooler_type=EngineCoolerType.LIQUID.value)
                | models.Q(radiator_mm__isnull=True),
                name="radiator_only_for_liquid_coolers",
                violation_error_message="Give a radiator size only for a liquid cooler.",
            ),
        ]


class Retailer(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True, help_text="Names the Retailer in the crawl command.")
    website = models.URLField()
    last_successful_crawl_at = models.DateTimeField(
        "last successful crawl",
        null=True,
        blank=True,
        editable=False,
        help_text="When a crawl last read every page of the Retailer's categories.",
    )
    last_successful_crawl_took = models.DurationField(
        null=True,
        blank=True,
        editable=False,
        help_text="From the first request to the last, including new Listings' own pages.",
    )
    last_crawl_started_at = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        help_text="When the latest crawl started, even if it failed. The next has to wait.",
    )
    busy_until = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        help_text="The time the Retailer asked us to come back at. It is not crawled before then.",
    )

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

    def awaiting_review(self):
        return self.filter(product__isnull=True, ignored=False)

    def matched_automatically(self):
        """Leaves out those that the maintainer has changed since."""
        latest = ReviewDecision.objects.filter(listing=models.OuterRef("pk"))
        return self.alias(latest_decision=models.Subquery(latest.values("decision")[:1])).filter(
            latest_decision=ReviewDecision.Decision.AUTOMATIC
        )

    def offers(self):
        """Matched Listings as Offers: in stock first, then the cheapest, then unavailable ones."""
        available = models.Q(missed_crawls__lt=settings.MISSED_CRAWLS_BEFORE_UNAVAILABLE)
        return (
            self.filter(product__isnull=False)
            .with_latest_check()
            .annotate(available=models.ExpressionWrapper(available, models.BooleanField()))
            # Whatever its last price check said, an unavailable Offer cannot be bought.
            .annotate(
                in_stock=models.ExpressionWrapper(
                    models.Q(available=True, in_stock=True), models.BooleanField()
                )
            )
            .select_related("retailer")
            .order_by(
                "-available",
                "-in_stock",
                models.F("price_egp").asc(nulls_last=True),
                "retailer",
                "pk",
            )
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
    missed_crawls = models.PositiveIntegerField(
        default=0,
        help_text="Successful crawls and complete uploads in a row that did not find the "
        "Listing. After enough of them, its Offer is unavailable.",
    )
    missed_at = models.DateTimeField(
        null=True,
        blank=True,
        editable=False,
        help_text="The time of the latest crawl or upload that did not find the Listing.",
    )
    # The Match, if there is one. Change it and `ignored` only through decide().
    product = models.ForeignKey(
        Product, null=True, blank=True, on_delete=models.PROTECT, related_name="listings"
    )
    ignored = models.BooleanField(
        default=False,
        help_text="Keeps the Listing out of the review queue, even after later crawls.",
    )

    objects = ListingQuerySet.as_manager()

    class Meta:
        ordering = ["retailer", "title"]
        constraints = [
            models.UniqueConstraint(fields=["retailer", "url"], name="unique_url_per_retailer"),
            models.CheckConstraint(
                condition=models.Q(product__isnull=True) | models.Q(ignored=False),
                name="listing_not_both_matched_and_ignored",
                violation_error_message="Match the Listing or ignore it, not both.",
            ),
        ]

    def __str__(self):
        return self.title

    @transaction.atomic
    def decide(
        self,
        *,
        product=None,
        ignored=False,
        suggestions,
        product_is_new=False,
        automatic=False,
    ):
        """Matches the Listing or ignores it. With neither, it awaits review again.

        `suggestions` are the Products that were suggested for it, best first.
        `automatic` is for a Match that nobody made.
        """
        self.product = product
        self.ignored = ignored
        # Only these, so that a crawl running at the same time is not undone.
        self.save(update_fields=["product", "ignored"])
        if product and automatic:
            decision = ReviewDecision.Decision.AUTOMATIC
        elif product:
            decision = ReviewDecision.Decision.MATCHED
        elif ignored:
            decision = ReviewDecision.Decision.IGNORED
        else:
            decision = ReviewDecision.Decision.RETURNED
        self.decisions.create(
            decision=decision,
            product=product,
            product_is_new=product_is_new,
            suggestions=[
                {
                    "product": suggestion.pk,
                    "part_number": suggestion.part_number,
                    "label": str(suggestion),
                }
                for suggestion in suggestions
            ],
        )


class ListingReview(Listing):
    """A Listing as the maintainer reviews it. Listing itself is what the crawler found."""

    class Meta:
        proxy = True
        verbose_name = "Listing to review"
        verbose_name_plural = "review queue"


class ReviewDecision(models.Model):
    """What was decided about a Listing at one time. The latest one applies.

    The maintainer made every decision except the automatic ones.
    """

    class Decision(models.TextChoices):
        MATCHED = "matched", "Matched"
        AUTOMATIC = "automatic", "Matched automatically"
        IGNORED = "ignored", "Ignored"
        RETURNED = "returned", "Returned to the review queue"

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="decisions")
    decision = models.CharField(max_length=20, choices=Decision)
    product = models.ForeignKey(
        Product,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="The Product it was matched to, unless that was deleted since.",
    )
    product_is_new = models.BooleanField(
        default=False,
        editable=False,
        help_text="The Product was created from the Listing, so it could not have been suggested.",
    )
    # A copy, so that it stays true after a Product is renamed or deleted.
    suggestions = models.JSONField(
        null=True,
        editable=False,
        help_text="The Products suggested at the time, best first. "
        "Missing for decisions made before there were suggestions.",
    )
    decided_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decided_at", "-pk"]

    def __str__(self):
        return self.get_decision_display()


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


def new_share_id():
    """Short enough to send, with too many possibilities (62 to the 12th) to guess."""
    return get_random_string(12)


class SharedBuild(models.Model):
    """A Build as it was when someone shared it. Never changed afterwards.

    It holds no prices, because whoever opens it sees the current ones.
    """

    id = models.CharField(max_length=12, primary_key=True, default=new_share_id, editable=False)
    shared_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.id


class SharedPart(models.Model):
    """One Product in a shared Build. The same storage drive can be there twice."""

    build = models.ForeignKey(SharedBuild, on_delete=models.CASCADE, related_name="parts")
    # Protected, because a shared Build would change if one of its Products were deleted.
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="+")

    class Meta:
        # Storage drives stay in the order they were chosen.
        ordering = ["pk"]

    def __str__(self):
        return str(self.product)
