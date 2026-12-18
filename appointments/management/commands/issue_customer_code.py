from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.management.base import BaseCommand, CommandError

from appointments.roles import role


class Command(BaseCommand):
    help = "Issue an activation or recovery code after checking a fictional customer's identity."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, **options):
        user = get_user_model().objects.filter(username=options["email"].strip().lower()).first()
        if not user or role(user) != "Customer":
            raise CommandError("Customer not found.")
        self.stdout.write("Give this code to the verified customer privately; it expires in one hour.")
        self.stdout.write(default_token_generator.make_token(user))
