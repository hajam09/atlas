from rest_framework import serializers

from .models import City, Country, State


class CountrySerializer(serializers.ModelSerializer):
    google_maps_url = serializers.URLField(read_only=True, allow_null=True)
    neighbours = serializers.SlugRelatedField(
        many=True,
        read_only=True,
        slug_field="iso2",
    )

    class Meta:
        model = Country
        fields = [
            "geoname_id",
            "name",
            "latitude",
            "longitude",
            "google_maps_url",
            "iso2",
            "iso3",
            "numeric_code",
            "currency",
            "capital",
            "continent",
            "dialling_code",
            "languages",
            "timezones",
            "neighbours",
            "flag",
        ]


class StateSerializer(serializers.ModelSerializer):
    country_code = serializers.CharField(source="country.iso2", read_only=True)
    google_maps_url = serializers.URLField(read_only=True, allow_null=True)

    class Meta:
        model = State
        fields = [
            "geoname_id",
            "name",
            "latitude",
            "longitude",
            "google_maps_url",
            "code",
            "type",
            "country_code",
        ]


class CitySerializer(serializers.ModelSerializer):
    country_code = serializers.CharField(source="country.iso2", read_only=True)
    google_maps_url = serializers.URLField(read_only=True)
    state_code = serializers.CharField(
        source="state.code",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = City
        fields = [
            "geoname_id",
            "name",
            "latitude",
            "longitude",
            "google_maps_url",
            "country_code",
            "state_code",
            "timezone",
            "feature_code",
        ]


class NearbyCitySerializer(CitySerializer):
    distance_km = serializers.FloatField(read_only=True)

    class Meta(CitySerializer.Meta):
        fields = CitySerializer.Meta.fields + ["distance_km"]


class NearbyQuerySerializer(serializers.Serializer):
    latitude = serializers.FloatField(required=False, min_value=-90, max_value=90)
    longitude = serializers.FloatField(required=False, min_value=-180, max_value=180)
    geoname_id = serializers.IntegerField(required=False, min_value=1)
    radius = serializers.FloatField(min_value=0.01)
    unit = serializers.ChoiceField(choices=["km", "mi"], default="km")

    def validate(self, attrs):
        has_point = "latitude" in attrs or "longitude" in attrs
        has_city = "geoname_id" in attrs
        if has_point and not ("latitude" in attrs and "longitude" in attrs):
            raise serializers.ValidationError(
                "Provide both latitude and longitude for a point."
            )
        if has_point == has_city:
            raise serializers.ValidationError(
                "Provide either geoname_id or both latitude and longitude."
            )
        max_radius = 12436 if attrs["unit"] == "mi" else 20015
        if attrs["radius"] > max_radius:
            raise serializers.ValidationError(
                {"radius": f"Radius must not exceed {max_radius} {attrs['unit']}."}
            )
        return attrs
