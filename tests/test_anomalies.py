from registry.anomalies import WINDOW, training_rows
from registry.demo_data import observations
from registry.management.commands.evaluate_ml import evaluate


def test_first_feature_uses_only_previous_observations():
    series = [item for item in observations() if item.municipality == 0 and item.category == "roads"]
    item, vector = next(training_rows(series))
    assert item == series[WINDOW]
    assert len(vector) == 2


def test_evaluation_has_holdout_and_both_methods():
    train, test, positives, top_k, results = evaluate()
    assert (train, test) == (216, 72)
    assert 0 < positives <= top_k < test
    assert len(results) == 2
    assert all(0 <= score <= 1 for metrics in results.values() for score in metrics)
