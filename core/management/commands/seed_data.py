import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


DEFAULT_SEED_DIR = (
    Path(settings.BASE_DIR) / "core" / "management" / "seed-data"
)


class Command(BaseCommand):
    help = "Seed core location models from GeoNames XML files."

    def add_arguments(self, parser):
        parser.add_argument(
            "--seed-dir",
            type=Path,
            default=DEFAULT_SEED_DIR,
            help="Directory containing SeedData XML files.",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=1000,
            help="Number of records to upsert per database batch.",
        )

    def handle(self, *args, **options):
        seed_dir = options["seed_dir"]
        batch_size = options["batch_size"]
        verbosity = options["verbosity"]
        if batch_size < 1:
            raise CommandError("--batch-size must be greater than zero.")
        if not seed_dir.is_dir():
            raise CommandError(f"Seed directory does not exist: {seed_dir}")

        files = sorted(
            seed_dir.glob("*.xml"),
            key=lambda path: (path.name.lower() != "currency.xml", path.name.lower()),
        )
        if not files:
            raise CommandError(f"No XML seed files found in {seed_dir}")

        self.related_ids = {}
        self.pending_many_to_many = []
        imported = defaultdict(int)

        with transaction.atomic():
            for path in files:
                counts = self._import_file(path, batch_size, verbosity)
                for model_name, count in counts.items():
                    imported[model_name] += count
            self._apply_many_to_many()

        summary = ", ".join(
            f"{model_name}: {count}"
            for model_name, count in sorted(imported.items())
        )
        self.stdout.write(self.style.SUCCESS(f"Seed records processed ({summary})."))
        self.stdout.write(
            "Source attribution: GeoNames, CC BY 4.0 "
            "(https://www.geonames.org/)."
        )

    def _import_file(self, path, batch_size, verbosity):
        buffers = defaultdict(list)
        counts = defaultdict(int)
        active_model = None
        try:
            events = ET.iterparse(path, events=("start", "end"))
            root = None
            for event, element in events:
                if root is None and event == "start":
                    root = element
                    if root.tag != "SeedData":
                        raise CommandError(
                            f"{path}: root element must be <SeedData>."
                        )
                    continue
                if event != "end" or element is root:
                    continue

                model = self._get_model(path, element.tag)
                if model is not active_model:
                    self._flush(buffers, path, min(batch_size, 500))
                    active_model = model
                values, relations = self._parse_attributes(
                    path,
                    model,
                    element.attrib,
                )
                unique_field = self._unique_field(path, model)
                unique_value = values.get(unique_field.attname)
                if unique_value is None:
                    raise CommandError(
                        f"{path}: <{element.tag}> is missing "
                        f"{unique_field.name!r}."
                    )

                instance = model(**values)
                buffers[model].append(instance)
                self.pending_many_to_many.extend(
                    (
                        model,
                        unique_field.name,
                        unique_value,
                        field,
                        lookup_field,
                        lookups,
                    )
                    for field, lookup_field, lookups in relations
                )
                counts[model.__name__] += 1
                element.clear()
                root.clear()

                if sum(len(items) for items in buffers.values()) >= batch_size:
                    self._flush(buffers, path, min(batch_size, 500))

            if root is None:
                raise CommandError(f"{path}: XML file is empty.")
        except ET.ParseError as exc:
            raise CommandError(f"{path}: invalid XML: {exc}") from exc

        self._flush(buffers, path, min(batch_size, 500))
        if verbosity >= 2:
            self.stdout.write(f"Loaded {path.name}: {dict(counts)}")
        return counts

    @staticmethod
    def _get_model(path, model_name):
        try:
            model = apps.get_model("core", model_name)
        except (LookupError, ValueError) as exc:
            raise CommandError(
                f"{path}: <{model_name}> is not a model in the core app."
            ) from exc
        if model._meta.abstract:
            raise CommandError(
                f"{path}: {model_name} is abstract and cannot be seeded."
            )
        return model

    def _parse_attributes(self, path, model, attributes):
        values = {}
        relations = []
        for key, raw_value in attributes.items():
            if "." in key:
                field_name, lookup_name = key.split(".", 1)
            else:
                field_name, lookup_name = key, None

            try:
                field = model._meta.get_field(field_name)
            except Exception as exc:
                raise CommandError(
                    f"{path}: <{model.__name__}> has no field {field_name!r}."
                ) from exc

            if field.many_to_many:
                if lookup_name is None:
                    raise CommandError(
                        f"{path}: many-to-many field {field_name!r} "
                        "must specify a related lookup, e.g. neighbours.iso2."
                    )
                lookup_field = self._lookup_field(path, field.remote_field.model, lookup_name)
                lookups = [
                    lookup_field.to_python(value.strip())
                    for value in raw_value.split(",")
                    if value.strip()
                ]
                relations.append((field, lookup_field, lookups))
                continue

            if field.is_relation:
                if not field.many_to_one and not field.one_to_one:
                    raise CommandError(
                        f"{path}: unsupported relation field {field_name!r}."
                    )
                related_model = field.remote_field.model
                if lookup_name is None:
                    related_lookup = related_model._meta.pk
                    lookup_value = related_lookup.to_python(raw_value)
                else:
                    related_lookup = self._lookup_field(
                        path,
                        related_model,
                        lookup_name,
                    )
                    lookup_value = related_lookup.to_python(raw_value)
                related_pk = self._related_pk(
                    path,
                    related_model,
                    related_lookup,
                    lookup_value,
                )
                values[field.attname] = field.target_field.to_python(related_pk)
                continue

            if lookup_name is not None:
                raise CommandError(
                    f"{path}: {field_name!r} is not a related field."
                )
            values[field.attname] = field.to_python(raw_value)
        return values, relations

    @staticmethod
    def _lookup_field(path, model, field_name):
        try:
            return model._meta.get_field(field_name)
        except Exception as exc:
            raise CommandError(
                f"{path}: {model.__name__} has no field {field_name!r}."
            ) from exc

    def _related_pk(self, path, model, lookup_field, lookup_value):
        cache_key = (model, lookup_field.name)
        related = self.related_ids.setdefault(cache_key, {})
        if lookup_value not in related:
            try:
                related[lookup_value] = model._default_manager.values_list(
                    "pk",
                    flat=True,
                ).get(**{lookup_field.name: lookup_value})
            except model.DoesNotExist as exc:
                raise CommandError(
                    f"{path}: no {model.__name__} found where "
                    f"{lookup_field.name}={lookup_value!r}."
                ) from exc
        return related[lookup_value]

    @staticmethod
    def _unique_field(path, model):
        fields = [
            field
            for field in model._meta.concrete_fields
            if not field.auto_created
        ]
        for field in fields:
            if field.primary_key and not field.auto_created:
                return field
        for field in fields:
            if field.unique:
                return field
        raise CommandError(
            f"{path}: {model.__name__} needs a non-auto unique field for upserts."
        )

    @staticmethod
    def _flush(buffers, path, batch_size):
        for model, objects in list(buffers.items()):
            if not objects:
                continue
            unique_field = Command._unique_field(path, model)
            update_fields = [
                field.name
                for field in model._meta.concrete_fields
                if not field.primary_key and field.name != unique_field.name
            ]
            model._default_manager.bulk_create(
                objects,
                batch_size=batch_size,
                update_conflicts=True,
                unique_fields=[unique_field.name],
                update_fields=update_fields,
            )
            buffers[model] = []

    def _apply_many_to_many(self):
        for (
            model,
            unique_field_name,
            unique_value,
            field,
            lookup_field,
            lookups,
        ) in self.pending_many_to_many:
            try:
                instance = model._default_manager.get(
                    **{unique_field_name: unique_value}
                )
            except model.DoesNotExist as exc:
                raise CommandError(
                    f"Could not find seeded {model.__name__} "
                    f"{unique_field_name}={unique_value!r}."
                ) from exc
            related_model = field.remote_field.model
            related = []
            for value in lookups:
                related.append(
                    self._related_pk(
                        "<many-to-many>",
                        related_model,
                        lookup_field,
                        value,
                    )
                )
            getattr(instance, field.name).set(related)
