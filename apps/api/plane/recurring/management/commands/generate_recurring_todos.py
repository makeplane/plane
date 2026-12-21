from django.core.management.base import BaseCommand

from plane.recurring.services import generate_due_todos


class Command(BaseCommand):
    help = "Generate all due recurring todo periods."

    def handle(self, *args, **options):
        result = generate_due_todos()
        self.stdout.write(
            self.style.SUCCESS(
                f"Generated {result['generated_periods']} todo periods and {result['generated_items']} items."
            )
        )
