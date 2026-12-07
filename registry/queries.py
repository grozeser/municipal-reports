from django.db.models import Sum

from .models import Metric, Version

PERIOD_FIELD = "version__report__period"


def current_metrics(municipality=None):
    rows = Metric.objects.filter(version__current=True)
    if municipality:
        rows = rows.filter(version__report__municipality=municipality)
    return rows


def month_totals(rows, through=None):
    if through:
        rows = rows.filter(version__report__period__lte=through)
    return rows.values(PERIOD_FIELD).annotate(
        received=Sum("received"), resolved=Sum("resolved"),
    ).order_by(f"-{PERIOD_FIELD}")


def upload_history(*, municipality=None, period=None, status=None):
    versions = Version.objects.select_related("report__municipality", "author").order_by("-pk")
    if municipality:
        versions = versions.filter(report__municipality=municipality)
    if period:
        versions = versions.filter(report__period=period)
    if status == "current":
        versions = versions.filter(current=True)
    elif status == "rejected":
        versions = versions.filter(accepted=False)
    elif status == "archived":
        versions = versions.filter(accepted=True, current=False)
    return versions
