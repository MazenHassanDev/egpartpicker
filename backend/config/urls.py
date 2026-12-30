from django.contrib import admin
from django.urls import path
from ninja import NinjaAPI

from catalog.api import router

api = NinjaAPI(title="Egypt PC Part Picker API")
api.add_router("", router)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", api.urls),
]
