import pytest

from services.api.schemas import RecommendationRequest
from services.engine.contracts import EngineRequest, recommend


def test_default_baseline_preserves_seconds_at_the_engine_boundary():
    body = RecommendationRequest.model_validate(
        {
            "job_id": "baseline-with-seconds",
            "duration_minutes": 60,
            "required_power_kw": 100,
            "earliest_start": "2026-11-26T10:30:30Z",
            "deadline": "2026-11-26T12:00:00Z",
            "allowed_zones": ["FI"],
        }
    )
    datacenter_id = "FI-HELSINKI-01"
    engine_request = EngineRequest.model_validate(
        {
            **body.model_dump(),
            "preferred_datacenter_id": datacenter_id,
            "datacenters": [
                {
                    "datacenter_id": datacenter_id,
                    "zone": "FI",
                    "base_pue": 1.2,
                    "max_power_kw": 500,
                    "hours": [
                        {
                            "timestamp": f"2026-11-26T{hour}:00:00Z",
                            "price_eur_per_mwh": price,
                            "temperature_c": 10,
                        }
                        for hour, price in [(10, 100), (11, 10)]
                    ],
                }
            ],
        }
    )

    (recommendation,) = recommend(engine_request).recommendations
    assert recommendation.baseline_cost_eur == pytest.approx(6.51)
    (hour,) = recommendation.model_dump(mode="json")["hourly_costs"]
    assert type(hour["minutes"]) is int
    assert hour["minutes"] == 60
