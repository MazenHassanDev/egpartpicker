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
