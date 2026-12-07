from hashlib import sha256
from itertools import groupby

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from registry.demo_data import DEMO_PERIOD, MUNICIPALITIES, observations
from registry.models import Metric, Municipality, Report, Version


class Command(BaseCommand):
    help = "Добавить вымышленные справочники и историю для демонстрации ML."

    def add_arguments(self, parser):
        parser.add_argument("--author", required=True, help="Логин существующего пользователя")

    @transaction.atomic
    def handle(self, *args, **options):
        users = get_user_model()
        try:
            author = users.objects.get_by_natural_key(options["author"])
        except users.DoesNotExist as error:
            raise CommandError("Сначала создайте пользователя командой createsuperuser.") from error
        municipalities = [Municipality.objects.get_or_create(name=name)[0] for name in MUNICIPALITIES]
        history = (item for item in observations() if item.period < DEMO_PERIOD)
        created = 0
        for (period, municipality), group in groupby(history, key=lambda item: (item.period, item.municipality)):
            report, is_new = Report.objects.get_or_create(
                municipality=municipalities[municipality], period=period,
            )
            if not is_new:
                continue
            digest = sha256(f"demo:{municipality}:{period}".encode()).hexdigest()
            version = report.versions.create(
                number=1, filename="Синтетическая история", sha256=digest, author=author,
                accepted=True, current=True,
            )
            Metric.objects.bulk_create([
                Metric(version=version, category=item.category, received=item.received,
                       resolved=item.resolved, excel_row=row)
                for row, item in enumerate(group, 2)
            ])
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Добавлено исторических отчётов: {created}."))
