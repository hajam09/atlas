from django.contrib import admin
from django.utils.html import format_html

from .models import City, Country, Currency, State


class LocationMapLinkMixin:
    readonly_fields = ("google_maps_link",)

    @admin.display(description="Google Maps")
    def google_maps_link(self, obj):
        if obj is None or not obj.google_maps_url:
            return "-"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer">View map</a>',
            obj.google_maps_url,
        )


@admin.register(Country)
class CountryAdmin(LocationMapLinkMixin, admin.ModelAdmin):
    list_display = (
        "name",
        "iso2",
        "iso3",
        "currency",
        "continent",
        "capital",
        "google_maps_link",
    )
    list_filter = ("continent", "currency")
    search_fields = ("name", "iso2", "iso3", "capital")
    list_select_related = ("currency",)
    list_per_page = 100


@admin.register(State)
class StateAdmin(LocationMapLinkMixin, admin.ModelAdmin):
    list_display = ("name", "country", "code", "type", "google_maps_link")
    list_filter = ("country", "type")
    search_fields = ("name", "code", "country__name", "country__iso2")
    list_select_related = ("country",)
    list_per_page = 100
    autocomplete_fields = ("country",)


@admin.register(City)
class CityAdmin(LocationMapLinkMixin, admin.ModelAdmin):
    list_display = (
        "name",
        "country",
        "state",
        "feature_code",
        "timezone",
        "google_maps_link",
    )
    list_filter = ("country", "state", "feature_code")
    search_fields = (
        "name",
        "geoname_id",
        "country__name",
        "country__iso2",
        "state__name",
    )
    list_select_related = ("country", "state")
    list_per_page = 100
    autocomplete_fields = ("country", "state")


@admin.register(Currency)
class CurrencyAdmin(admin.ModelAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")
    ordering = ("code",)
    list_per_page = 100
