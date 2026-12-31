from django.contrib import admin

from .models import (
    BiosSupport,
    Cpu,
    CpuGeneration,
    CrawlFailure,
    Listing,
    Motherboard,
    PriceCheck,
    Retailer,
    Socket,
)

admin.site.site_header = "Egypt PC Part Picker"
admin.site.register([Socket, CpuGeneration])


@admin.register(Cpu)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "manufacturer", "part_number", "socket"]
    list_filter = ["manufacturer", "socket"]
    list_select_related = ["socket"]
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


class BiosSupportInline(admin.TabularInline):
    model = BiosSupport
    extra = 0


@admin.register(Motherboard)
class MotherboardAdmin(ProductAdmin):
    inlines = [BiosSupportInline]


@admin.register(Retailer)
class RetailerAdmin(admin.ModelAdmin):
    # Each Retailer needs its own crawler, which finds it by its slug.
    readonly_fields = ["slug"]

    def has_add_permission(self, request):
        return False


class CollectedByCrawl:
    """The maintainer can look at what the crawler stored, but not change it."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class PriceCheckInline(CollectedByCrawl, admin.TabularInline):
    model = PriceCheck
    fields = ["checked_at", "price_egp", "in_stock"]


@admin.register(Listing)
class ListingAdmin(CollectedByCrawl, admin.ModelAdmin):
    list_display = [
        "title",
        "retailer",
        "category",
        "price",
        "in_stock",
        "part_number",
        "last_checked",
    ]
    list_filter = ["retailer", "category"]
    list_select_related = ["retailer"]
    search_fields = ["title", "part_number", "url"]
    inlines = [PriceCheckInline]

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
        return listing.last_checked_at


@admin.register(CrawlFailure)
class CrawlFailureAdmin(CollectedByCrawl, admin.ModelAdmin):
    list_display = ["failed_at", "retailer", "url", "reason"]
    list_filter = ["retailer"]
    list_select_related = ["retailer"]
