from urllib.parse import urlencode

from django.db import models
from django.core.validators import MaxValueValidator, MinValueValidator


class Location(models.Model):
    geoname_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=200, db_index=True)
    latitude = models.FloatField(
        null=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.FloatField(
        null=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )

    class Meta:
        abstract = True
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def google_maps_url(self):
        if self.latitude is None or self.longitude is None:
            return None
        query = urlencode(
            {"api": "1", "query": f"{self.latitude},{self.longitude}"}
        )
        return f"https://www.google.com/maps/search/?{query}"


class Currency(models.Model):
    code = models.CharField(max_length=3, primary_key=True)
    name = models.CharField(max_length=100)

    class Meta:
        verbose_name_plural = "currencies"

    def __str__(self):
        return self.name


class Country(Location):
    iso2 = models.CharField(max_length=2, unique=True)
    iso3 = models.CharField(max_length=3, unique=True)
    numeric_code = models.CharField(max_length=3, blank=True)
    currency = models.ForeignKey(
        Currency,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="countries",
    )
    capital = models.CharField(max_length=200, blank=True)
    continent = models.CharField(max_length=2, blank=True)
    dialling_code = models.CharField(max_length=30, blank=True)
    languages = models.CharField(max_length=255, blank=True)
    timezones = models.TextField(blank=True)
    neighbours = models.ManyToManyField("self", blank=True, symmetrical=True)

    class Meta(Location.Meta):
        verbose_name_plural = "countries"

    @property
    def flag(self):
        return "".join(chr(127397 + ord(letter)) for letter in self.iso2.upper())


class State(Location):
    country = models.ForeignKey(
        Country,
        on_delete=models.CASCADE,
        related_name="states",
    )
    code = models.CharField(max_length=20)
    type = models.CharField(max_length=20, blank=True)

    class Meta(Location.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["country", "code"],
                name="unique_state_code_per_country",
            ),
        ]


class City(Location):
    country = models.ForeignKey(
        Country,
        on_delete=models.CASCADE,
        related_name="cities",
    )
    state = models.ForeignKey(
        State,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="cities",
    )
    latitude = models.FloatField(
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.FloatField(
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    timezone = models.CharField(max_length=64, blank=True)
    feature_code = models.CharField(max_length=10, blank=True)

    class Meta(Location.Meta):
        verbose_name_plural = "cities"
        indexes = [
            models.Index(fields=["latitude", "longitude"], name="city_coords_idx"),
            models.Index(fields=["country", "name"], name="city_country_name_idx"),
            models.Index(fields=["state", "name"], name="city_state_name_idx"),
        ]
