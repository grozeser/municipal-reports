from dataclasses import asdict
from hashlib import sha256

from django.db import transaction
from django.db.models import Max

from .models import Metric, Report, Version
from .workbook import read_report


def import_report(*, municipality, period, filename, data, author):
    digest = sha256(data).hexdigest()
    rows, issues = read_report(data)

    with transaction.atomic():
        report, _ = Report.objects.get_or_create(municipality=municipality, period=period)
        report = Report.objects.select_for_update().get(pk=report.pk)
        previous = report.versions.filter(sha256=digest).first()
        if previous is not None:
            return previous, False

        number = (report.versions.aggregate(last=Max("number"))["last"] or 0) + 1
        accepted = not issues
        if accepted:
            report.versions.filter(current=True).update(current=False)
        version = report.versions.create(
            number=number, filename=filename, sha256=digest, author=author,
            accepted=accepted, current=accepted, issues=issues,
        )
        if accepted:
            Metric.objects.bulk_create([Metric(version=version, **asdict(row)) for row in rows])
        return version, True
