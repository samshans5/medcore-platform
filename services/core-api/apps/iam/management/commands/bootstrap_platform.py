from django.core.management.base import BaseCommand, CommandError
from apps.iam.models import Role, User


class Command(BaseCommand):
    help = "Idempotently creates the initial Platform SuperAdmin without hardcoded credentials."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True, help="SuperAdmin email")
        parser.add_argument("--full-name", required=True, help="SuperAdmin full name")
        parser.add_argument("--password", required=True, help="SuperAdmin initial password")

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        if User.objects.filter(role=Role.PLATFORM_SUPERADMIN).exists():
            self.stdout.write(self.style.WARNING("Platform SuperAdmin already exists. Skipping."))
            return

        if len(options["password"]) < 12:
            raise CommandError("Password must be at least 12 characters.")

        user = User.objects.create_superuser(
            email=email,
            password=options["password"],
            full_name=options["full_name"],
        )
        self.stdout.write(self.style.SUCCESS(f"Provisioned Platform SuperAdmin: {user.email}"))
