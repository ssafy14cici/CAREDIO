from worker.ai.preictal_hr_rule import score_hr_rise


def _item(mean_nn: float) -> dict:
    return {"features": {"MeanNN": mean_nn}}


def test_score_hr_rise_detects_twenty_percent_increase():
    items = [_item(1000.0) for _ in range(24)]
    items.extend([_item(800.0) for _ in range(6)])

    result = score_hr_rise(items)

    assert result.status == "HR_RISE"
    assert result.baseline_hr == 60.0
    assert result.recent_hr == 75.0
    assert result.increase_ratio == 0.25
    assert 0.5 <= result.score < 0.8


def test_score_hr_rise_scores_high_increase_as_critical_band():
    items = [_item(1000.0) for _ in range(24)]
    items.extend([_item(750.0) for _ in range(6)])

    result = score_hr_rise(items)

    assert result.status == "HR_RISE"
    assert result.increase_ratio == 0.3333
    assert result.score >= 0.8


def test_score_hr_rise_ignores_invalid_meann_values():
    items = [{"features": {"MeanNN": None}}, {"features": {"SDNN": 42.0}}]

    result = score_hr_rise(items)

    assert result.status == "INSUFFICIENT_MEANN"
    assert result.score == 0.0
    assert result.valid_points == 0
