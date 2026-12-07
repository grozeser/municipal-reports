from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import close_old_connections, connection, connections
from django.urls import reverse

from registry.imports import import_report
from registry.models import Metric, Municipality, Report, Version

DEMO = Path(__file__).resolve().parents[1] / "demo"
PERIOD = date(2026, 11, 1)


def post_file(client, municipality, filename):
    return client.post(reverse("upload"), {
        "municipality": municipality.pk,
        "period": "2026-11",
        "file": SimpleUploadedFile(filename, (DEMO / filename).read_bytes()),
    }, follow=True)


@pytest.fixture
def staff(django_user_model):
    return django_user_model.objects.create_user(username="employee", password="random-test-pass-98")


@pytest.mark.django_db
def test_demo_through_web(client, staff):
    municipality = Municipality.objects.create(name="Северный округ")
    client.force_login(staff)
    first = post_file(client, municipality, "01_valid.xlsx")
    assert first.context["version"].number == 1
    assert client.get(reverse("registry")).context["totals"][0]["received"] == 120

    rejected = post_file(client, municipality, "02_with_errors.xlsx")
    version = rejected.context["version"]
    assert not version.accepted
    assert {(item["row"], item["column"]) for item in version.issues} == {(3, "C"), (4, "B")}
    assert not version.metrics.exists()
    assert "Решено больше" in rejected.content.decode()
    assert client.get(reverse("registry")).context["totals"][0]["received"] == 120

    corrected = post_file(client, municipality, "03_corrected.xlsx")
    version = corrected.context["version"]
    assert version.number == 3 and version.current
    assert corrected.context["siblings"].count() == 3
    assert client.get(reverse("registry")).context["totals"][0]["received"] == 125

    duplicate = post_file(client, municipality, "03_corrected.xlsx")
    assert duplicate.context["version"].pk == version.pk
    assert "Этот файл уже загружен" in duplicate.content.decode()
    assert Version.objects.count() == 3
    assert Metric.objects.count() == 6

    assert post_file(client, municipality, "01_valid.xlsx").context["version"].number == 1
    assert client.get(reverse("registry")).context["totals"][0]["received"] == 125


@pytest.mark.django_db
def test_pages_require_login_and_post_requires_csrf(client, staff):
    from django.test import Client

    for url in (reverse("registry"), reverse("upload"), reverse("version", args=[1]),
                reverse("demo_file", args=["01_valid"])):
        assert client.get(url).url.startswith(reverse("login"))
    guarded = Client(enforce_csrf_checks=True)
    guarded.force_login(staff)
    assert guarded.post(reverse("upload")).status_code == 403
    assert guarded.get(reverse("logout")).status_code == 405


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("names", [
    ("01_valid.xlsx", "01_valid.xlsx"),
    ("01_valid.xlsx", "03_corrected.xlsx"),
])
def test_concurrent_first_import(names, staff):
    assert connection.vendor == "postgresql"
    municipality = Municipality.objects.create(name="Северный округ")
    barrier = Barrier(2, timeout=10)

    def upload(filename):
        close_old_connections()
        try:
            data = (DEMO / filename).read_bytes()
            barrier.wait()
            version, created = import_report(
                municipality=municipality, period=PERIOD, filename=filename, data=data, author=staff,
            )
            return version.pk, created
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(upload, names))

    assert Report.objects.count() == 1
    assert Version.objects.count() == len(set(names))
    assert sum(created for _, created in results) == len(set(names))
    assert Version.objects.filter(current=True).count() == 1
    assert Version.objects.get(current=True).number == len(set(names))
    assert Metric.objects.filter(version__current=True).count() == 3


@pytest.mark.django_db
def test_ml_uses_history_and_leaves_validity_to_rules(client, staff):
    from django.core.management import call_command

    call_command("seed_demo", author=staff.username)
    municipality = Municipality.objects.get(name="Северный округ")
    client.force_login(staff)
    response = post_file(client, municipality, "03_corrected.xlsx")
    assert response.context["version"].current
    assert any(item["row"] == 2 for item in response.context["warnings"])

@pytest.mark.django_db
def test_failed_metric_write_restores_previous_version(monkeypatch, staff):
    municipality = Municipality.objects.create(name="Северный округ")

    def upload(filename):
        return import_report(municipality=municipality, period=PERIOD, author=staff,
                             filename=filename, data=(DEMO / filename).read_bytes())

    previous, _ = upload("01_valid.xlsx")

    def fail(_metrics):
        raise RuntimeError("interrupted metric write")

    monkeypatch.setattr(Metric.objects, "bulk_create", fail)
    with pytest.raises(RuntimeError, match="interrupted metric write"):
        upload("03_corrected.xlsx")

    assert Version.objects.get(current=True).pk == previous.pk
    assert Version.objects.count() == 1
    assert Metric.objects.count() == 3
