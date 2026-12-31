from django import forms
from django.contrib import admin, messages
from django.db import models
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.timezone import localtime

from .builds import PRODUCTS
from .models import (
    BiosSupport,
    Case,
    Chipset,
    Cooler,
    Cpu,
    CpuGeneration,
    CrawlFailure,
    GraphicsCard,
    Listing,
    ListingReview,
    Memory,
    Motherboard,
    PowerSupply,
    PriceCheck,
    Product,
    Retailer,
    ReviewDecision,
    Socket,
    Storage,
)

admin.site.site_header = "Egypt PC Part Picker"
admin.site.register([Socket, CpuGeneration, Chipset])

# In the address of the screen that adds a Product, names the Listing it is created from.
FROM_LISTING = "from_listing"


class ProductAdmin(admin.ModelAdmin):
    """What the screens of every category have in common."""

    list_display = ["name", "manufacturer", "part_number"]
    list_filter = ["manufacturer"]
    search_fields = ["name", "manufacturer", "part_number"]

    def get_fieldsets(self, request, obj=None):
        identity = ["manufacturer", "name", "part_number"]
        sources = ["spec_sources"]
        specs = [
            name
            for name in self.get_fields(request, obj)
            if name not in identity and name not in sources
        ]
        return [
            (None, {"fields": identity}),
            (
                "Specs",
                {
                    "fields": specs + sources,
                    "description": "Leave a spec blank if you cannot confirm it. "
                    "The website will show it as not known.",
                },
            ),
        ]

    def get_changeform_initial_data(self, request):
        if listing := self._source_listing(request):
            return known_details(listing)
        return super().get_changeform_initial_data(request)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change and (listing := self._source_listing(request)):
            listing.decide(product=obj)

    def add_view(self, request, form_url="", extra_context=None):
        if FROM_LISTING in request.GET:
            extra_context = (extra_context or {}) | {
                "show_save_and_add_another": False,
                "show_save_and_continue": False,
            }
        return super().add_view(request, form_url, extra_context)

    def response_add(self, request, obj, post_url_continue=None):
        # Django's other redirects keep the Listing in the address, and so would match it to the
        # next Product as well.
        if listing := self._source_listing(request):
            self.message_user(request, f"Added {obj} and matched “{listing}”.", messages.SUCCESS)
            return redirect("admin:catalog_listingreview_changelist")
        return super().response_add(request, obj, post_url_continue)

    def _source_listing(self, request):
        """The Listing that a new Product is being created from, if any."""
        if listing_id := request.GET.get(FROM_LISTING):
            return get_object_or_404(Listing, pk=listing_id)


def known_details(listing):
    """What a Listing already says about its Product. The maintainer corrects the rest."""
    manufacturer, name = "", listing.title
    for known in Product.objects.order_by("manufacturer").values_list("manufacturer", flat=True):
        if listing.title.lower().startswith(f"{known.lower()} "):
            manufacturer, name = known, listing.title[len(known) :].strip()
    return {"manufacturer": manufacturer, "name": name, "part_number": listing.part_number}


@admin.register(Memory)
class MemoryAdmin(ProductAdmin):
    list_display = [*ProductAdmin.list_display, "memory_type", "capacity_gb"]
    list_filter = [*ProductAdmin.list_filter, "memory_type"]


@admin.register(GraphicsCard)
class GraphicsCardAdmin(ProductAdmin):
    list_display = [*ProductAdmin.list_display, "chipset"]
    list_filter = [*ProductAdmin.list_filter, "chipset"]
    list_select_related = ["chipset"]


@admin.register(PowerSupply)
class PowerSupplyAdmin(ProductAdmin):
    list_display = [*ProductAdmin.list_display, "capacity_watts"]


@admin.register(Storage)
class StorageAdmin(ProductAdmin):
    list_display = [*ProductAdmin.list_display, "connection", "capacity_gb"]
    list_filter = [*ProductAdmin.list_filter, "connection"]


@admin.register(Case)
class CaseAdmin(ProductAdmin):
    list_display = [*ProductAdmin.list_display, "largest_motherboard"]
    list_filter = [*ProductAdmin.list_filter, "largest_motherboard"]


@admin.register(Cooler)
class CoolerAdmin(ProductAdmin):
    list_display = [*ProductAdmin.list_display, "cooler_type"]
    list_filter = [*ProductAdmin.list_filter, "cooler_type", "sockets"]
    # Unlike in Django's usual list, clearing every socket takes no modifier key.
    formfield_overrides = {models.ManyToManyField: {"widget": forms.CheckboxSelectMultiple}}


class SocketedAdmin(ProductAdmin):
    list_display = [*ProductAdmin.list_display, "socket"]
    list_filter = [*ProductAdmin.list_filter, "socket"]
    list_select_related = ["socket"]


@admin.register(Cpu)
class CpuAdmin(SocketedAdmin):
    pass


class BiosSupportInline(admin.TabularInline):
    model = BiosSupport
    extra = 0


@admin.register(Motherboard)
class MotherboardAdmin(SocketedAdmin):
    inlines = [BiosSupportInline]


@admin.register(Retailer)
class RetailerAdmin(admin.ModelAdmin):
    list_display = ["name", "last_successful_crawl_at", "crawl_took", "asked_to_wait_until"]
    # Each Retailer needs its own crawler, which finds it by its slug.
    readonly_fields = ["slug", "last_successful_crawl_at", "crawl_took", "asked_to_wait_until"]
    empty_value_display = "Never"

    # Crawls from before this was recorded have a time but no duration.
    @admin.display(
        description="last successful crawl took",
        ordering="last_successful_crawl_took",
        empty_value="Not known",
    )
    def crawl_took(self, retailer):
        return retailer.last_successful_crawl_took

    @admin.display(ordering="busy_until", empty_value="-")
    def asked_to_wait_until(self, retailer):
        return retailer.busy_until

    def has_add_permission(self, request):
        return False


class ReadOnly:
    """The maintainer can look at what was recorded, but not change it."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class PriceCheckInline(ReadOnly, admin.TabularInline):
    model = PriceCheck
    fields = ["checked_at", "price_egp", "in_stock"]


class ListingScreen(admin.ModelAdmin):
    """Lists Listings with their latest price and stock."""

    list_display = [
        "title",
        "retailer",
        "category",
        "price",
        "in_stock",
        "part_number",
        "last_checked",
        "missed_crawls",
    ]
    list_filter = ["retailer", "category"]
    list_select_related = ["retailer"]
    search_fields = ["title", "part_number", "url"]

    def get_queryset(self, request):
        return super().get_queryset(request).with_latest_check()

    @admin.display(description="price (EGP)", ordering="price_egp")
    def price(self, listing):
        return listing.price_egp

    @admin.display(boolean=True, ordering="in_stock")
    def in_stock(self, listing):
        return listing.in_stock

    @admin.display(ordering="last_checked_at")
    def last_checked(self, listing):
        # Django formats times in lists by itself, but not on a Listing's own screen.
        return date_format(localtime(listing.last_checked_at), "DATETIME_FORMAT")


@admin.register(Listing)
class ListingAdmin(ReadOnly, ListingScreen):
    inlines = [PriceCheckInline]


class ReviewFilter(admin.SimpleListFilter):
    """Shows what awaits review unless asked for something else."""

    title = "review"
    parameter_name = "review"

    def lookups(self, request, model_admin):
        return [("matched", "Matched"), ("ignored", "Ignored"), ("all", "All")]

    def choices(self, changelist):
        unfiltered, *others = super().choices(changelist)
        return [unfiltered | {"display": "Awaiting review"}, *others]

    def queryset(self, request, queryset):
        match self.value():
            case "matched":
                return queryset.filter(product__isnull=False)
            case "ignored":
                return queryset.filter(ignored=True)
            case "all":
                return queryset
        return queryset.awaiting_review()


class ReviewDecisionInline(ReadOnly, admin.TabularInline):
    model = ReviewDecision
    verbose_name_plural = "decisions, newest first"
    fields = ["decided_at", "decision", "product"]
    readonly_fields = ["decided_at"]


class ListingReviewForm(forms.ModelForm):
    class Meta:
        model = ListingReview
        fields = ["product", "ignored"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The current Match stays selectable even if the Retailer moved the Listing since.
        self.fields["product"].queryset = Product.objects.filter(
            Q(category=self.instance.category) | Q(pk=self.instance.product_id)
        )


@admin.register(ListingReview)
class ListingReviewAdmin(ListingScreen):
    form = ListingReviewForm
    list_display = [*ListingScreen.list_display, "product"]
    list_select_related = ["retailer", "product"]
    list_filter = [ReviewFilter, *ListingScreen.list_filter]
    actions = ["ignore"]
    as_found = [
        "title",
        "retailer",
        "category",
        "url",
        "part_number",
        "price",
        "in_stock",
        "last_checked",
    ]
    readonly_fields = [*as_found, "new_product"]
    fieldsets = [
        ("What the Retailer says", {"fields": as_found}),
        (
            "Your decision",
            {
                "fields": ["product", "new_product", "ignored"],
                "description": "Match the Listing to a Product, or ignore it. "
                "Clear both to return it to the review queue.",
            },
        ),
    ]
    inlines = [ReviewDecisionInline]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if form.changed_data:
            obj.decide(product=obj.product, ignored=obj.ignored)

    @admin.display(description="new Product")
    def new_product(self, listing):
        options = PRODUCTS[listing.category].model._meta
        address = reverse(
            f"admin:catalog_{options.model_name}_add", query={FROM_LISTING: listing.pk}
        )
        return format_html(
            '<a href="{}">Create a {} from this Listing</a>', address, options.verbose_name
        )

    @admin.action(description="Ignore selected Listings", permissions=["change"])
    def ignore(self, request, queryset):
        """Leaves Matches alone. Undoing one is a decision about that Listing."""
        listings = list(queryset.awaiting_review())
        for listing in listings:
            listing.decide(ignored=True)
        self.message_user(request, f"Listings ignored: {len(listings)}.", messages.SUCCESS)


@admin.register(CrawlFailure)
class CrawlFailureAdmin(ReadOnly, admin.ModelAdmin):
    list_display = ["failed_at", "retailer", "url", "reason"]
    list_filter = ["retailer"]
    list_select_related = ["retailer"]
