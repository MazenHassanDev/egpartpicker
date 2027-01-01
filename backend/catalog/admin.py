from django import forms
from django.contrib import admin, messages
from django.contrib.admin.views.main import ChangeList
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.formats import date_format
from django.utils.html import format_html, format_html_join
from django.utils.timezone import localdate, localtime

from crawl.uploads import READERS, import_pages

from .builds import PRODUCTS
from .models import (
    BiosSupport,
    Case,
    Category,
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
from .suggestions import add_suggestions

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
        listing = None if change else self._source_listing(request)
        if listing:
            # Before the new Product exists, or it would count as one that was suggested.
            add_suggestions([listing])
        super().save_model(request, obj, form, change)
        if listing:
            listing.decide(product=obj, suggestions=listing.suggestions, product_is_new=True)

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
    list_display = ["name", "last_successful_crawl_at"]
    # Each Retailer needs its own crawler, which finds it by its slug.
    readonly_fields = ["slug", "last_successful_crawl_at"]
    empty_value_display = "Never"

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


class SeveralFilesInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class SeveralFilesField(forms.FileField):
    def clean(self, data, initial=None):
        if not data:
            return super().clean(data, initial)  # Says that there must be one.
        return [super(SeveralFilesField, self).clean(file, initial) for file in data]


class UploadForm(forms.Form):
    """Saved pages of one Retailer's category. Only those with a page reader can be chosen."""

    category = forms.ChoiceField(label="Retailer and category")
    saved_on = forms.DateField(
        label="Date the pages were saved",
        initial=localdate,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    # An empty file is reported by name with the others, instead of refusing them all.
    files = SeveralFilesField(
        label="Saved pages",
        allow_empty_file=True,
        widget=SeveralFilesInput(attrs={"accept": ".html,.htm"}),
        help_text="Every page of the category, in any order.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.retailers = {
            retailer.slug: retailer for retailer in Retailer.objects.filter(slug__in=READERS)
        }
        self.fields["category"].choices = [
            ("", "---------"),
            *(
                (
                    retailer.name,
                    [
                        (f"{slug}/{category}", f"{retailer}: {Category(category).label}")
                        for category in READERS[slug].saved_categories
                    ],
                )
                for slug, retailer in self.retailers.items()
            ),
        ]

    def clean_category(self):
        slug, category = self.cleaned_data["category"].split("/")
        return self.retailers[slug], Category(category)

    def clean_saved_on(self):
        if self.cleaned_data["saved_on"] > localdate():
            raise ValidationError("This date is in the future.")
        return self.cleaned_data["saved_on"]


@admin.register(Listing)
class ListingAdmin(ReadOnly, ListingScreen):
    inlines = [PriceCheckInline]
    change_list_template = "admin/catalog/listing/change_list.html"

    def get_urls(self):
        upload = path(
            "upload/", self.admin_site.admin_view(self.upload), name="catalog_listing_upload"
        )
        return [upload, *super().get_urls()]

    def changelist_view(self, request, extra_context=None):
        can_upload = {"can_upload": self.can_upload(request)}
        return super().changelist_view(request, (extra_context or {}) | can_upload)

    def can_upload(self, request):
        return request.user.has_perm("catalog.add_listing")

    def upload(self, request):
        """Imports category pages that the maintainer saved in a browser."""
        if not self.can_upload(request):
            raise PermissionDenied
        form = UploadForm(request.POST or None, request.FILES or None)
        report = None
        if form.is_valid():
            retailer, category = form.cleaned_data["category"]
            report = import_pages(
                retailer, category, form.cleaned_data["saved_on"], form.cleaned_data["files"]
            )
        context = self.admin_site.each_context(request) | {
            "title": "Upload saved pages",
            "opts": self.opts,
            "form": form,
            "report": report,
        }
        return TemplateResponse(request, "admin/catalog/listing/upload.html", context)


class ReviewFilter(admin.SimpleListFilter):
    """Shows what awaits review unless asked for something else."""

    title = "review"
    parameter_name = "review"

    def lookups(self, request, model_admin):
        return [
            ("matched", "Matched"),
            ("automatic", "Matched automatically"),
            ("ignored", "Ignored"),
            ("all", "All"),
        ]

    def choices(self, changelist):
        unfiltered, *others = super().choices(changelist)
        return [unfiltered | {"display": "Awaiting review"}, *others]

    def queryset(self, request, queryset):
        match self.value():
            case "matched":
                return queryset.filter(product__isnull=False)
            case "automatic":
                return queryset.matched_automatically()
            case "ignored":
                return queryset.filter(ignored=True)
            case "all":
                return queryset
        return queryset.awaiting_review()


class ReviewDecisionInline(ReadOnly, admin.TabularInline):
    model = ReviewDecision
    verbose_name_plural = "decisions, newest first"
    fields = ["decided_at", "decision", "product", "suggested"]
    readonly_fields = ["decided_at", "suggested"]

    @admin.display(description="suggested at the time")
    def suggested(self, decision):
        if decision.suggestions is None:
            return "Not recorded"
        return numbered_list(suggestion["label"] for suggestion in decision.suggestions)


def numbered_list(labels, css_class=""):
    """The labels as a numbered list, or "None"."""
    items = format_html_join("", "<li>{}</li>", ((label,) for label in labels))
    return format_html('<ol class="{}">{}</ol>', css_class, items) if items else "None"


class ListingReviewForm(forms.ModelForm):
    class Meta:
        model = ListingReview
        fields = ["product", "ignored"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The current Match stays selectable even if the Retailer moved the Listing since.
        field = self.fields["product"]
        field.queryset = Product.objects.filter(
            Q(category=self.instance.category) | Q(pk=self.instance.product_id)
        )
        likely = self.instance.suggestions
        field.choices = [
            ("", field.empty_label),
            ("Likely Products, best first", [(product.pk, str(product)) for product in likely]),
            (
                "Other Products",
                [(product.pk, str(product)) for product in field.queryset if product not in likely],
            ),
        ]


class ReviewQueue(ChangeList):
    def get_results(self, request):
        super().get_results(request)
        self.result_list = add_suggestions(self.result_list)


@admin.register(ListingReview)
class ListingReviewAdmin(ListingScreen):
    form = ListingReviewForm
    list_display = ["title", "likely_products", *ListingScreen.list_display[1:], "product"]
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
    readonly_fields = [*as_found, "likely_products", "new_product"]
    fieldsets = [
        ("What the Retailer says", {"fields": as_found}),
        (
            "Your decision",
            {
                "fields": ["likely_products", "product", "new_product", "ignored"],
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

    def get_changelist(self, request, **kwargs):
        return ReviewQueue

    def get_object(self, request, object_id, from_field=None):
        listing = super().get_object(request, object_id, from_field)
        if listing:
            add_suggestions([listing])
        return listing

    def save_model(self, request, obj, form, change):
        if form.changed_data:
            obj.decide(product=obj.product, ignored=obj.ignored, suggestions=obj.suggestions)

    @admin.display(description="likely Products")
    def likely_products(self, listing):
        """Only Suggestions. Choosing one below, and saving, is what makes a Match."""
        return numbered_list(listing.suggestions, css_class="likely-products")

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
        listings = add_suggestions(queryset.awaiting_review())
        for listing in listings:
            listing.decide(ignored=True, suggestions=listing.suggestions)
        self.message_user(request, f"Listings ignored: {len(listings)}.", messages.SUCCESS)


@admin.register(CrawlFailure)
class CrawlFailureAdmin(ReadOnly, admin.ModelAdmin):
    list_display = ["failed_at", "retailer", "url", "reason"]
    list_filter = ["retailer"]
    list_select_related = ["retailer"]
