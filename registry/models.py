from django.conf import settings
from django.db import models
from django.db.models import F, Q

CATEGORIES = {
    "lighting": "Освещение",
    "roads": "Дороги",
    "cleaning": "Благоустройство",
}


class Municipality(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class Report(models.Model):
    municipality = models.ForeignKey(Municipality, on_delete=models.PROTECT)
    period = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["municipality", "period"], name="one_report_per_month"),
            models.CheckConstraint(condition=Q(period__day=1), name="report_month_starts_on_first"),
        ]


class Version(models.Model):
    report = models.ForeignKey(Report, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    filename = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    accepted = models.BooleanField()
    current = models.BooleanField(default=False)
    issues = models.JSONField(default=list, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["report", "number"], name="unique_version_number"),
            models.UniqueConstraint(fields=["report", "sha256"], name="unique_file_per_report"),
            models.UniqueConstraint(fields=["report"], condition=Q(current=True), name="one_current_version"),
            models.CheckConstraint(condition=Q(current=False) | Q(accepted=True), name="current_must_be_accepted"),
        ]


class Metric(models.Model):
    version = models.ForeignKey(Version, on_delete=models.PROTECT, related_name="metrics")
    category = models.CharField(max_length=24, choices=CATEGORIES)
    received = models.PositiveIntegerField()
    resolved = models.PositiveIntegerField()
    excel_row = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["version", "category"], name="unique_category_per_version"),
            models.CheckConstraint(condition=Q(resolved__lte=F("received")), name="resolved_at_most_received"),
        ]
