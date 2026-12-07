from datetime import date
from math import cos, pi
from random import Random

from .anomalies import Observation
from .models import CATEGORIES

DEMO_PERIOD = date(2026, 11, 1)
MUNICIPALITIES = ("Северный округ", "Восточный округ", "Западный округ", "Южный округ")
TRAIN_MONTHS = 18


def observations(*, include_test=False):
    random = Random(42)
    months = 24 if include_test else TRAIN_MONTHS
    for month in range(months):
        year, offset = divmod(month + 4, 12)
        period = date(2025 + year, offset + 1, 1)
        for municipality in range(len(MUNICIPALITIES)):
            for position, category in enumerate(CATEGORIES):
                seasonal = 1 + 0.18 * cos(2 * pi * (month + position) / 12)
                received = max(1, round((42 - position * 8 + municipality * 12) * seasonal + random.gauss(0, 3)))
                resolved = round(received * random.uniform(0.65, 0.92))
                injected = month >= TRAIN_MONTHS and (month + municipality * 2 + position * 3) % 7 == 0
                if injected and month % 2:
                    received *= 4
                elif injected:
                    resolved = round(received * 0.19)
                yield Observation(period, municipality, category, received, resolved, injected)
