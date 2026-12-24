import os
import shutil

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Clear migration files and delete the SQLite database"

    def handle(self, *args, **options):
        migrations_dir = r"C:\Users\HM\Documents\Projects\nikkah\core\migrations"
        database_file = r"C:\Users\HM\Documents\Projects\nikkah\db.sqlite3"

        # Delete everything in migrations except __init__.py
        if os.path.exists(migrations_dir):
            for item in os.listdir(migrations_dir):
                item_path = os.path.join(migrations_dir, item)

                if item == "__init__.py":
                    continue

                if os.path.isfile(item_path) or os.path.islink(item_path):
                    os.remove(item_path)
                elif os.path.isdir(item_path):
                    shutil.rmtree(item_path)

            self.stdout.write(self.style.SUCCESS(
                "Migration files deleted. __init__.py preserved."
            ))

        # Delete SQLite database
        if os.path.exists(database_file):
            os.remove(database_file)
            self.stdout.write(self.style.SUCCESS(
                "db.sqlite3 deleted."
            ))
        else:
            self.stdout.write("db.sqlite3 not found.")

        self.stdout.write(self.style.SUCCESS("Project reset complete!"))
