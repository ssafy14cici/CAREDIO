from __future__ import annotations

from dataclasses import asdict, dataclass
from math import isfinite
from statistics import mean
from time import perf_counter
from typing import Any


MEAN_NN_KEYS = ("MeanNN", "HRV_MeanNN", "meanNN", "mean_nn")
RECENT_WINDOW_COUNT = 6
MIN_RISE_RATIO = 0.20
HIGH_RISE_RATIO = 0.30


@dataclass(frozen=True)
class HRRiseResult:
    score: float
    processing_duration: float
    baseline_hr: float | None
    recent_hr: float | None
    increase_ratio: float | None
    valid_points: int
    status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if isfinite(number) else None


def _mean_nn_ms(features: dict[str, Any]) -> float | None:
    for key in MEAN_NN_KEYS:
        mean_nn = _to_float(features.get(key))
        if mean_nn and mean_nn > 0:
            return mean_nn
    return None


def _heart_rates(feature_items: list[dict[str, Any]]) -> list[float]:
    heart_rates: list[float] = []
    for item in feature_items:
        features = item.get("features") if isinstance(item, dict) else None
        if not isinstance(features, dict):
            continue
        mean_nn = _mean_nn_ms(features)
        if mean_nn is None:
            continue
        heart_rates.append(60000.0 / mean_nn)
    return heart_rates


def _score_from_increase(increase_ratio: float) -> float:
    if increase_ratio <= 0:
        return 0.0
    if increase_ratio < MIN_RISE_RATIO:
        return round(min(0.49, increase_ratio / MIN_RISE_RATIO * 0.49), 3)
    if increase_ratio < HIGH_RISE_RATIO:
        ratio_span = HIGH_RISE_RATIO - MIN_RISE_RATIO
        return round(0.5 + (increase_ratio - MIN_RISE_RATIO) / ratio_span * 0.3, 3)
    return round(min(1.0, 0.8 + (increase_ratio - HIGH_RISE_RATIO) / 0.2 * 0.2), 3)


def score_hr_rise(
    feature_items: list[dict[str, Any]],
    *,
    recent_window_count: int = RECENT_WINDOW_COUNT,
) -> HRRiseResult:
    """Score preictal risk from HR rise estimated by MeanNN.

    MeanNN is stored in milliseconds by NeuroKit HRV, so HR(bpm) = 60000 / MeanNN.
    The latest short window is compared against the preceding baseline window.
    """
    started_at = perf_counter()
    heart_rates = _heart_rates(feature_items)

    if len(heart_rates) < 2:
        return HRRiseResult(
            score=0.0,
            processing_duration=round(perf_counter() - started_at, 3),
            baseline_hr=None,
            recent_hr=None,
            increase_ratio=None,
            valid_points=len(heart_rates),
            status="INSUFFICIENT_MEANN",
        )

    recent_count = min(max(1, recent_window_count), len(heart_rates) // 2)
    baseline = heart_rates[:-recent_count]
    recent = heart_rates[-recent_count:]

    baseline_hr = mean(baseline)
    recent_hr = mean(recent)
    if baseline_hr <= 0:
        increase_ratio = None
        score = 0.0
        status = "INVALID_BASELINE"
    else:
        increase_ratio = (recent_hr - baseline_hr) / baseline_hr
        score = _score_from_increase(increase_ratio)
        status = "HR_RISE" if increase_ratio >= MIN_RISE_RATIO else "NORMAL"

    return HRRiseResult(
        score=score,
        processing_duration=round(perf_counter() - started_at, 3),
        baseline_hr=round(baseline_hr, 3),
        recent_hr=round(recent_hr, 3),
        increase_ratio=round(increase_ratio, 4) if increase_ratio is not None else None,
        valid_points=len(heart_rates),
        status=status,
    )
