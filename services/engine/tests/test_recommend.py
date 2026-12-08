"""Executable K3 acceptance cases; call the real recommend(), never a mock."""

import json
import logging
from datetime import timedelta
from pathlib import Path

import pytest

from services.engine import contracts


CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "recommend_cases.json").read_text(encoding="utf-8")
)


@pytest.fixture(params=CASES, ids=lambda case: case["name"])
def recommend_case(request):
    return request.param


def test_fixture_is_valid_k3_input(recommend_case):
    """Fixture errors must be distinguishable from missing engine implementation."""
    request = contracts.EngineRequest.model_validate(recommend_case["request"])
    assert request.job_id == "k3-test"


def test_recommend_matches_k3_case(recommend_case, caplog):
    request = contracts.EngineRequest.model_validate(recommend_case["request"])
    original = request.model_dump(mode="json")
    expected = recommend_case["expected"]
    with caplog.at_level(logging.WARNING):
        response = contracts.recommend(request)

    assert isinstance(response, contracts.EngineResponse), (
        "recommend() must return EngineResponse; the current contract stub returns None"
    )
    # Revalidate even models constructed without Pydantic validation.
    contracts.EngineResponse.model_validate(response.model_dump())
    assert request.model_dump(mode="json") == original, "recommend() mutated its input"
    assert response.job_id == request.job_id
    assert response.reason == expected["reason"]
    assert len(response.recommendations) == len(expected["recommendations"])
    actual_by_flag = {rec.is_fallback: rec for rec in response.recommendations}
    assert len(actual_by_flag) == len(response.recommendations)

    for exp in expected["recommendations"]:
        assert exp["is_fallback"] in actual_by_flag
        rec = actual_by_flag[exp["is_fallback"]]
        assert rec.target_datacenter == exp["target_datacenter"]
        assert rec.recommended_start.isoformat().replace("+00:00", "Z") == exp["recommended_start"]
        assert rec.recommended_end == rec.recommended_start + timedelta(minutes=request.duration_minutes)
        assert request.earliest_start <= rec.recommended_start
        assert rec.recommended_end <= request.deadline
        assert rec.recommendation_id is None
        for field in ("estimated_cost_eur", "baseline_cost_eur", "estimated_energy_kwh"):
            assert getattr(rec, field) == pytest.approx(exp[field], rel=1e-8, abs=1e-6)
        savings = exp["baseline_cost_eur"] - exp["estimated_cost_eur"]
        assert rec.estimated_savings_eur == pytest.approx(savings)
        if exp["baseline_cost_eur"] == 0:
            assert rec.estimated_savings_percent is None
        else:
            assert rec.estimated_savings_percent == pytest.approx(savings / exp["baseline_cost_eur"] * 100)
        assert rec.baseline_has_estimated_price is exp["baseline_has_estimated_price"]
        assert [hour.minutes for hour in rec.hourly_costs] == exp["minutes"]

        dc = next(dc for dc in request.datacenters if dc.datacenter_id == rec.target_datacenter)
        assert dc.max_power_kw >= request.required_power_kw
        source = {hour.timestamp: hour for hour in dc.hours}
        for index, hour in enumerate(rec.hourly_costs):
            assert hour.timestamp == rec.recommended_start + timedelta(hours=index)
            row = source[hour.timestamp]
            assert hour.price_eur_per_mwh == row.price_eur_per_mwh
            assert hour.temperature_c == row.temperature_c
            assert hour.price_is_estimated is row.price_is_estimated
            # Approved FR-ENG-01: None uses base_pue without price fallback.
            expected_pue = dc.base_pue
            if row.temperature_c is not None:
                expected_pue += 0.008 * max(0, row.temperature_c - 10)
            assert hour.pue == pytest.approx(expected_pue)
            assert hour.cost_eur == pytest.approx(
                request.required_power_kw * hour.pue * hour.minutes / 60 * row.price_eur_per_mwh / 1000
            )
        assert rec.estimated_cost_eur == pytest.approx(sum(h.cost_eur for h in rec.hourly_costs))
        assert rec.estimated_energy_kwh == pytest.approx(
            sum(request.required_power_kw * h.pue * h.minutes / 60 for h in rec.hourly_costs)
        )
        assert rec.is_fallback is (
            rec.baseline_has_estimated_price or any(h.price_is_estimated for h in rec.hourly_costs)
        )

    if recommend_case["name"] == "no_weather":
        assert any(record.levelno >= logging.WARNING for record in caplog.records)
