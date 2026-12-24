from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from rest_framework.test import APITestCase

from .models import City, Country, State


class PublicLocationApiTests(APITestCase):
    def setUp(self):
        self.country = Country.objects.create(
            geoname_id=100,
            name="United States",
            iso2="US",
            iso3="USA",
        )
        self.state = State.objects.create(
            geoname_id=200,
            name="Washington",
            country=self.country,
            code="WA",
            type="state",
        )
        self.origin = City.objects.create(
            geoname_id=1001,
            name="Seattle",
            country=self.country,
            state=self.state,
            latitude=47.6062,
            longitude=-122.3321,
            feature_code="PPLA",
        )
        City.objects.create(
            geoname_id=1002,
            name="Tacoma",
            country=self.country,
            state=self.state,
            latitude=47.2529,
            longitude=-122.4443,
            feature_code="PPL",
        )

    def test_country_state_and_city_filters(self):
        response = self.client.get("/api/countries/", {"code": "us"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["iso2"], "US")
        self.assertIsNone(response.data["results"][0]["google_maps_url"])

        response = self.client.get("/api/states/", {"country": "USA"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["code"], "WA")
        self.assertEqual(response.data["results"][0]["type"], "state")

        response = self.client.get(
            "/api/cities/",
            {"country": "US", "state": "WA", "feature_code": "PPL"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [city["name"] for city in response.data["results"]],
            ["Tacoma"],
        )
        self.assertEqual(
            response.data["results"][0]["google_maps_url"],
            "https://www.google.com/maps/search/?api=1&query=47.2529%2C-122.4443",
        )

    def test_nearby_search_accepts_city_origin_and_miles(self):
        response = self.client.get(
            "/api/cities/nearby/",
            {
                "geoname_id": self.origin.geoname_id,
                "radius": 40,
                "unit": "mi",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [city["name"] for city in response.data["results"]],
            ["Tacoma"],
        )
        self.assertGreater(response.data["results"][0]["distance_km"], 0)

    def test_nearby_search_requires_city_or_coordinate_pair(self):
        response = self.client.get(
            "/api/cities/nearby/",
            {"latitude": 47.6, "radius": 25},
        )

        self.assertEqual(response.status_code, 400)


class SeedDataCommandTests(APITestCase):
    def test_seed_command_resolves_foreign_keys_and_neighbours_idempotently(self):
        xml = """\
<SeedData>
  <Currency code="GBP" name="Pound Sterling"/>
  <Country geoname_id="9001" name="United Kingdom" iso2="GB" iso3="GBR"
           currency.code="GBP" neighbours.iso2="IE"/>
  <Country geoname_id="9002" name="Ireland" iso2="IE" iso3="IRL"/>
  <State geoname_id="9101" name="England" country.iso2="GB" code="GB.ENG"/>
  <City geoname_id="9201" name="London" country.iso2="GB"
        state.geoname_id="9101" latitude="51.5072" longitude="-0.1276"/>
</SeedData>
"""
        with TemporaryDirectory() as temp_dir:
            seed_file = Path(temp_dir) / "gb.xml"
            seed_file.write_text(xml, encoding="utf-8")
            for _ in range(2):
                call_command(
                    "seed_data",
                    seed_dir=Path(temp_dir),
                    stdout=StringIO(),
                )

        london = City.objects.get(geoname_id=9201)
        self.assertEqual(london.country.iso2, "GB")
        self.assertEqual(london.state.code, "GB.ENG")
        self.assertEqual(london.country.currency.code, "GBP")
        self.assertEqual(
            list(london.country.neighbours.values_list("iso2", flat=True)),
            ["IE"],
        )
        self.assertEqual(City.objects.filter(geoname_id=9201).count(), 1)
