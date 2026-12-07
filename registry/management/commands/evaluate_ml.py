from collections import defaultdict

from django.core.management.base import BaseCommand

from registry.anomalies import WINDOW, features, fit, training_rows
from registry.demo_data import observations


def evaluate():
    data = list(observations(include_test=True))
    periods = sorted({item.period for item in data})
    train = [item for item in data if item.period < periods[-6]]
    test = [item for item in data if item.period >= periods[-6]]
    vectors = [vector for _, vector in training_rows(train)]
    model = fit(vectors)

    # Freeze history at the split so injected holdout errors cannot affect later features.
    by_series = defaultdict(list)
    for item in train:
        by_series[item.municipality, item.category].append(item)
    holdout = [
        features(item.received, item.resolved, by_series[item.municipality, item.category][-WINDOW:])[0]
        for item in test
    ]
    ranked_scores = {
        "Отклонение от медианы": [abs(vector[0]) for vector in holdout],
        "Isolation Forest": -model.score_samples(holdout),
    }
    top_k = max(1, len(test) // 5)
    positives = sum(item.is_anomaly for item in test)
    results = {}
    for name, scores in ranked_scores.items():
        ranked = sorted(zip(scores, test), key=lambda pair: pair[0], reverse=True)
        hits = sum(item.is_anomaly for _, item in ranked[:top_k])
        results[name] = (hits / top_k, hits / positives)
    return len(train), len(test), positives, top_k, results


class Command(BaseCommand):
    help = "Сравнить два метода ранжирования на более поздних синтетических месяцах."

    def handle(self, *args, **options):
        train, test, positives, top_k, results = evaluate()
        self.stdout.write(f"История: {train}, тест: {test}, размеченных выбросов: {positives}, K: {top_k}.")
        for name, (precision, recall) in results.items():
            self.stdout.write(f"{name}: Precision@K={precision:.3f}, Recall@K={recall:.3f}")
