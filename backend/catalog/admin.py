from django.contrib import admin

from .models import Cpu, Motherboard, Socket

admin.site.site_header = "Egypt PC Part Picker"
admin.site.register(Socket)


@admin.register(Cpu, Motherboard)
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
