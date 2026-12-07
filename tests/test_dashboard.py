import csv
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from registry.middleware import MAX_MULTIPART_BODY
from registry.models import Municipality, Version
from test_registry import post_file

pytestmark = pytest.mark.django_db


@pytest.fixture
def signed_in(client):
    user = get_user_model().objects.create_user(username="analyst")
    client.force_login(user)
    return client


def test_filters_keep_summary_on_current_versions(signed_in):
    north = Municipality.objects.create(name="Северный округ")
    south = Municipality.objects.create(name="Южный округ")
    post_file(signed_in, north, "01_valid.xlsx")
    rejected = post_file(signed_in, north, "02_with_errors.xlsx").context["version"]
    corrected = post_file(signed_in, north, "03_corrected.xlsx")
    post_file(signed_in, south, "01_valid.xlsx")

    response = signed_in.get(reverse("registry"), {
        "municipality": north.pk, "period": "2026-11", "status": "rejected",
    })
    assert response.status_code == 200
    assert response.context["focus"]["received"] == 125
    assert response.context["resolution_rate"] == 70
    assert list(response.context["history"]) == [rejected]
    assert corrected.context["previous"].number == 1
    assert corrected.context["metrics"][0].received_change == 5


def test_selected_month_with_no_report_is_not_replaced(signed_in):
    municipality = Municipality.objects.create(name="Северный округ")
    post_file(signed_in, municipality, "01_valid.xlsx")
    response = signed_in.get(reverse("registry"), {"period": "2026-12"})
    assert response.context["focus"] is None
    assert response.context["totals"][0]["received"] == 120
    assert signed_in.get(reverse("registry"), {"period": "2026-2"}).status_code == 400


def test_export_scopes_current_snapshots_and_escapes_excel(signed_in):
    municipality = Municipality.objects.create(name="=1+1")
    post_file(signed_in, municipality, "01_valid.xlsx")
    post_file(signed_in, municipality, "03_corrected.xlsx")
    other = Municipality.objects.create(name="Южный округ")
    post_file(signed_in, other, "01_valid.xlsx")

    response = signed_in.get(reverse("export_csv"), {"municipality": municipality.pk})
    assert response.headers["Content-Disposition"] == 'attachment; filename="registry-2026-11.csv"'
    reader = csv.DictReader(StringIO(response.content.decode("utf-8-sig")), delimiter=";")
    rows = list(reader)
    assert len(rows) == 3
    assert sum(int(row["Поступило"]) for row in rows) == 125
    assert {row["Муниципалитет"] for row in rows} == {"'=1+1"}
    assert {row["Версия"] for row in rows} == {"2"}
    assert Client().get(reverse("export_csv")).status_code == 302


def test_oversized_body_is_rejected_before_csrf_reads_it(signed_in):
    user = get_user_model().objects.get(username="analyst")
    guarded = Client(enforce_csrf_checks=True)
    guarded.force_login(user)
    response = guarded.post(reverse("upload"), {}, CONTENT_LENGTH=str(MAX_MULTIPART_BODY + 1))
    assert response.status_code == 413
    assert not Version.objects.exists()


def test_history_is_paginated(signed_in):
    for number in range(13):
        municipality = Municipality.objects.create(name=f"Округ {number}")
        post_file(signed_in, municipality, "01_valid.xlsx")

    response = signed_in.get(reverse("registry"), {"period": "2026-11", "page": 2})
    assert response.context["page"].paginator.count == 13
    assert len(response.context["history"]) == 1
    assert response.context["history_query"] == "period=2026-11"
