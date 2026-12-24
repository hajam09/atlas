from django.urls import path

from .views import CityListView, CountryListView, NearbyCityListView, StateListView

app_name = "core"

urlpatterns = [
    path("countries/", CountryListView.as_view(), name="country-list"),
    path("states/", StateListView.as_view(), name="state-list"),
    path("cities/", CityListView.as_view(), name="city-list"),
    path("cities/nearby/", NearbyCityListView.as_view(), name="nearby-city-list"),
]
