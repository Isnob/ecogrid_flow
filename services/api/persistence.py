"""Persist K3 results in the caller's PostgreSQL transaction."""

from psycopg import Connection

from services.engine.contracts import EngineRequest, EngineResponse

from .schemas import Recommendation


def save_recommendations(
    conn: Connection, request: EngineRequest, result: EngineResponse
) -> list[Recommendation]:
    conn.execute(
        """
        INSERT INTO jobs (job_id, duration_minutes, required_power_kw, earliest_start,
                          deadline, preferred_datacenter_id, baseline_start)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (job_id) DO UPDATE SET
            duration_minutes = EXCLUDED.duration_minutes,
            required_power_kw = EXCLUDED.required_power_kw,
            earliest_start = EXCLUDED.earliest_start,
            deadline = EXCLUDED.deadline,
            preferred_datacenter_id = EXCLUDED.preferred_datacenter_id,
            baseline_start = EXCLUDED.baseline_start
        """,
        (
            request.job_id, request.duration_minutes, request.required_power_kw,
            request.earliest_start, request.deadline, request.preferred_datacenter_id,
            request.baseline_start,
        ),
    )
    recommendations = []
    for item in result.recommendations:
        (recommendation_id,) = conn.execute(
            """
            INSERT INTO recommendations
                (job_id, datacenter_id, recommended_start, recommended_end,
                 estimated_energy_kwh, estimated_cost, baseline_cost, estimated_savings, is_fallback)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING recommendation_id
            """,
            (
                request.job_id, item.target_datacenter, item.recommended_start, item.recommended_end,
                item.estimated_energy_kwh, item.estimated_cost_eur, item.baseline_cost_eur,
                item.estimated_savings_eur, item.is_fallback,
            ),
        ).fetchone()
        recommendations.append(
            Recommendation(
                recommendation_id=recommendation_id,
                **item.model_dump(exclude={
                    "recommendation_id", "estimated_energy_kwh", "baseline_has_estimated_price",
                }),
            )
        )
    return recommendations
