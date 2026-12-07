from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from math import log1p
from statistics import median

from sklearn.ensemble import IsolationForest

from .models import Metric

WINDOW = 6
MIN_TRAINING_ROWS = 24


@dataclass(frozen=True)
class Observation:
    period: date
    municipality: int
    category: str
    received: int
    resolved: int
    is_anomaly: bool = False


def features(received, resolved, previous):
    typical = median(item.received for item in previous)
    rate = resolved / received if received else 0
    return (log1p(received) - log1p(typical), rate), typical


def training_rows(observations):
    histories = defaultdict(list)
    for item in sorted(observations, key=lambda row: row.period):
        history = histories[item.municipality, item.category]
        if len(history) >= WINDOW:
            vector, _ = features(item.received, item.resolved, history[-WINDOW:])
            yield item, vector
        history.append(item)


def fit(vectors):
    return IsolationForest(n_estimators=100, contamination=0.1, random_state=42).fit(vectors)


def version_warnings(version, metrics):
    if not metrics:
        return None

    history = [
        Observation(*row) for row in Metric.objects.filter(
            version__current=True, version__report__period__lt=version.report.period,
        ).values_list(
            "version__report__period", "version__report__municipality_id",
            "category", "received", "resolved",
        ).order_by("version__report__period", "pk")
    ]
    vectors = [vector for _, vector in training_rows(history)]
    if len(vectors) < MIN_TRAINING_ROWS:
        return None

    candidates = []
    for metric in metrics:
        previous = [
            item for item in history
            if item.municipality == version.report.municipality_id and item.category == metric.category
        ][-WINDOW:]
        if len(previous) == WINDOW:
            vector, typical = features(metric.received, metric.resolved, previous)
            candidates.append((metric, vector, typical))
    if not candidates:
        return None

    model = fit(vectors)
    predictions = model.decision_function([vector for _, vector, _ in candidates])
    return [
        {"row": metric.excel_row, "category": metric.get_category_display(),
         "received": metric.received, "typical": typical, "score": round(float(-score), 4)}
        for (metric, _, typical), score in zip(candidates, predictions)
        if score < 0
    ]
