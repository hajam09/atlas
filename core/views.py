from django.db.models import F, FloatField, Value
from django.db.models.functions import ACos, Cos, Greatest, Least, Radians, Sin
from rest_framework.exceptions import NotFound
from rest_framework.generics import ListAPIView

from .models import City, Country, State
from .serializers import (
    CitySerializer,
    CountrySerializer,
    NearbyCitySerializer,
    NearbyQuerySerializer,
    StateSerializer,
)

EARTH_RADIUS_KM = 6371.0088
KM_PER_MILE = 1.609344


def country_filter(queryset, country_code, relation=""):
    prefix = f"{relation}__" if relation else ""
    iso2 = queryset.filter(**{f"{prefix}iso2__iexact": country_code})
    iso3 = queryset.filter(**{f"{prefix}iso3__iexact": country_code})
    return iso2 | iso3


class CountryListView(ListAPIView):
    serializer_class = CountrySerializer

    def get_queryset(self):
        queryset = Country.objects.select_related("currency").prefetch_related(
            "neighbours"
        )
        search = self.request.query_params.get("search")
        code = self.request.query_params.get("code")
        if search:
            queryset = queryset.filter(name__icontains=search)
        if code:
            queryset = country_filter(queryset, code)
        return queryset.order_by("name")


class StateListView(ListAPIView):
    serializer_class = StateSerializer

    def get_queryset(self):
        queryset = State.objects.select_related("country")
        country = self.request.query_params.get("country")
        name = self.request.query_params.get("search")
        code = self.request.query_params.get("code")
        if country:
            queryset = country_filter(queryset, country, relation="country")
        if name:
            queryset = queryset.filter(name__icontains=name)
        if code:
            queryset = queryset.filter(code__iexact=code)
        return queryset.order_by("name")


class CityListView(ListAPIView):
    serializer_class = CitySerializer

    def get_queryset(self):
        queryset = City.objects.select_related("country", "state")
        country = self.request.query_params.get("country")
        state = self.request.query_params.get("state")
        name = self.request.query_params.get("search")
        feature_code = self.request.query_params.get("feature_code")
        if country:
            queryset = country_filter(queryset, country, relation="country")
        if state:
            queryset = queryset.filter(state__code__iexact=state)
        if name:
            queryset = queryset.filter(name__icontains=name)
        if feature_code:
            queryset = queryset.filter(feature_code__iexact=feature_code)
        return queryset.order_by("name")


class NearbyCityListView(ListAPIView):
    serializer_class = NearbyCitySerializer

    def get_queryset(self):
        params = NearbyQuerySerializer(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        values = params.validated_data

        origin_id = values.get("geoname_id")
        if origin_id is not None:
            origin = City.objects.filter(geoname_id=origin_id).first()
            if origin is None:
                raise NotFound("No city found with that geoname_id.")
            latitude, longitude = origin.latitude, origin.longitude
        else:
            latitude = values["latitude"]
            longitude = values["longitude"]

        radius_km = values["radius"]
        if values["unit"] == "mi":
            radius_km *= KM_PER_MILE

        origin_lat = Radians(Value(latitude, output_field=FloatField()))
        origin_lon = Radians(Value(longitude, output_field=FloatField()))
        target_lat = Radians(F("latitude"))
        target_lon = Radians(F("longitude"))
        cosine = (
            Cos(origin_lat) * Cos(target_lat) * Cos(target_lon - origin_lon)
            + Sin(origin_lat) * Sin(target_lat)
        )
        angular_distance = ACos(Least(Value(1.0), Greatest(Value(-1.0), cosine)))
        distance = angular_distance * Value(EARTH_RADIUS_KM)

        queryset = City.objects.select_related("country", "state")
        if origin_id is not None:
            queryset = queryset.exclude(geoname_id=origin_id)
        return queryset.annotate(
            distance_km=distance,
        ).filter(
            distance_km__lte=radius_km,
        ).order_by("distance_km", "name")
