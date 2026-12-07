import csv

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from .anomalies import version_warnings
from .forms import RegistryFilters, UploadForm
from .imports import import_report
from .models import Version
from .queries import PERIOD_FIELD, current_metrics, month_totals, upload_history

HISTORY_PAGE_SIZE = 12


@login_required
@require_safe
def registry(request):
    filters = RegistryFilters(request.GET)
    selected = filters.cleaned_data if filters.is_valid() else {}
    municipality, period = selected.get("municipality"), selected.get("period")
    rows = current_metrics(municipality)
    totals = list(month_totals(rows, period)[:6])
    focus_period = period or (totals[0][PERIOD_FIELD] if totals else None)
    focus = totals[0] if totals and totals[0][PERIOD_FIELD] == focus_period else None
    scale = max((item["received"] for item in totals), default=0) or 1
    for item in totals:
        item["received_width"] = round(item["received"] * 100 / scale)
        item["resolved_width"] = round(item["resolved"] * 100 / scale)
    resolution_rate = round(focus["resolved"] / focus["received"] * 100) if focus and focus["received"] else None
    history = upload_history(municipality=municipality, period=period, status=selected.get("status"))
    page = Paginator(history, HISTORY_PAGE_SIZE).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    return render(request, "registry/index.html", {
        "filters": filters, "page": page, "history": page.object_list, "history_query": query.urlencode(),
        "totals": totals, "focus": focus, "focus_period": focus_period, "resolution_rate": resolution_rate,
        "municipality": municipality,
    }, status=400 if filters.errors else 200)


def safe_csv_text(value):
    # Excel may evaluate a formula after discarding leading whitespace.
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\r", "\t", "\n")):
        return "'" + value
    return value


@login_required
@require_safe
def export_csv(request):
    filters = RegistryFilters(request.GET)
    if not filters.is_valid():
        return HttpResponse("Укажите допустимый муниципалитет и месяц.", status=400)
    municipality, period = filters.cleaned_data["municipality"], filters.cleaned_data["period"]
    metrics = current_metrics(municipality)
    if period is None:
        period = metrics.order_by(f"-{PERIOD_FIELD}").values_list(PERIOD_FIELD, flat=True).first()
    rows = metrics.filter(version__report__period=period).select_related(
        "version__report__municipality",
    ).order_by("version__report__municipality__name", "excel_row", "pk")

    response = HttpResponse("\ufeff", content_type="text/csv; charset=utf-8")
    month = period.isoformat()[:7] if period else "empty"
    response["Content-Disposition"] = f'attachment; filename="registry-{month}.csv"'
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["Месяц", "Муниципалитет", "Категория", "Поступило", "Решено", "Версия"])
    for row in rows.iterator(chunk_size=1000):
        writer.writerow([
            month, safe_csv_text(row.version.report.municipality.name), row.get_category_display(),
            row.received, row.resolved, row.version.number,
        ])
    return response


@login_required
@require_http_methods(["GET", "POST"])
def upload(request):
    if request.method == "POST":
        form = UploadForm(request.POST, request.FILES)
    else:
        form = UploadForm(initial={
            "municipality": request.GET.get("municipality"), "period": request.GET.get("period"),
        })
    if request.method == "POST" and form.is_valid():
        uploaded = form.cleaned_data["file"]
        version, created = import_report(
            municipality=form.cleaned_data["municipality"], period=form.cleaned_data["period"],
            filename=uploaded.name, data=uploaded.read(), author=request.user,
        )
        if not created:
            messages.info(request, "Этот файл уже загружен. Открыта существующая версия.")
        return redirect("version", pk=version.pk)
    return render(request, "registry/upload.html", {"form": form})


@login_required
@require_safe
def version(request, pk):
    record = get_object_or_404(
        Version.objects.select_related("report__municipality", "author"), pk=pk,
    )
    metrics = list(record.metrics.order_by("excel_row"))
    siblings = record.report.versions.order_by("-number")
    previous = siblings.filter(accepted=True, number__lt=record.number).first() if metrics else None
    if previous:
        by_category = {row.category: row for row in previous.metrics.all()}
        for row in metrics:
            baseline = by_category.get(row.category)
            if baseline:
                row.received_change = row.received - baseline.received
                row.resolved_change = row.resolved - baseline.resolved
    return render(request, "registry/version.html", {
        "version": record, "metrics": metrics, "siblings": siblings, "previous": previous,
        "warnings": version_warnings(record, metrics),
    })


@login_required
@require_safe
def demo_file(request, name):
    if name not in {"01_valid", "02_with_errors", "03_corrected"}:
        raise Http404
    path = settings.BASE_DIR / "demo" / f"{name}.xlsx"
    return FileResponse(path.open("rb"), as_attachment=True, filename=path.name)
