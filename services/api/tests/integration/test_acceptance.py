"""K4 -> K3 -> real PostgreSQL acceptance tests for ID24_EGF-40."""
from datetime import datetime, timedelta, timezone

import pytest

from .conftest import PATH, START
from services.api.schemas import ErrorResponse, RecommendationResponse


def persisted(system, job):
    return system.conn.execute('''SELECT recommendation_id, estimated_cost,
        baseline_cost, estimated_energy_kwh, is_fallback, calculated_at
        FROM recommendations WHERE job_id=%s ORDER BY recommendation_id''', (job,)).fetchall()


def assert_success(response, system, job):
    assert response.status_code == 200, response.text
    body = RecommendationResponse.model_validate(response.json())
    assert body.job_id == job
    rows = persisted(system, job)
    assert len(rows) == len(body.recommendations)
    for row, rec in zip(rows, body.recommendations):
        assert row[0] == rec.recommendation_id
        assert float(row[1]) == pytest.approx(rec.estimated_cost_eur, abs=1e-4)
        assert float(row[2]) == pytest.approx(rec.baseline_cost_eur, abs=1e-4)
        assert row[4] == rec.is_fallback
        assert 'estimated_energy_kwh' not in response.json()['recommendations'][0]
    assert len({r[5] for r in rows}) == 1
    assert system.conn.execute('SELECT COUNT(*) FROM jobs WHERE job_id=%s', (job,)).fetchone()[0] == 1
    return body


def test_happy_path_geo_arbitrage(system, seed, payload, post):
    seed()
    seed((30, 20, 10, 25), zone='DE-LU')
    seed((70, 50, 60, 80), zone='SE3')
    payload['allowed_zones'] = ['FI', 'DE-LU', 'SE3']
    body = assert_success(post(payload), system, payload['job_id'])
    (rec,) = body.recommendations
    assert rec.target_datacenter == 'DE-FRANKFURT-01'
    assert rec.recommended_start == START + timedelta(hours=2)
    assert rec.estimated_cost_eur == pytest.approx(1.2)
    assert rec.baseline_cost_eur == pytest.approx(12)
    assert rec.estimated_savings_eur == pytest.approx(10.8)
    assert not rec.is_fallback
    assert len(body.search_timelines) == 3
    assert float(persisted(system, payload['job_id'])[0][3]) == pytest.approx(120)
    assert system.outbound == []  # Includes the unique job_id; HTTP is forbidden, even if caught.


def test_partial_hour_pue_and_energy(system, seed, payload, post):
    seed((100, 40))
    payload.update(duration_minutes=90, deadline=(START + timedelta(minutes=90)).isoformat())
    for i, temperature in enumerate((25, 35)):
        system.conn.execute('''INSERT INTO open_meteo_forecast
            (datacenter_id,forecast_time,temperature_2m) VALUES ('FI-HELSINKI-01',%s,%s)''',
            (START + timedelta(hours=i), temperature))
    body = assert_success(post(payload), system, payload['job_id'])
    rec = body.recommendations[0]
    assert [h.minutes for h in rec.hourly_costs] == [60, 30]
    assert [h.pue for h in rec.hourly_costs] == pytest.approx([1.32, 1.4])
    assert rec.estimated_cost_eur == pytest.approx(16)
    assert float(persisted(system, payload['job_id'])[0][3]) == pytest.approx(202)


def test_fallback_from_real_21_day_archive(system, seed, payload, post):
    for days in range(1, 22):
        # A non-symmetric sample distinguishes the median from an arithmetic mean.
        prices = (1000, 1000, 1000, 1000) if days == 1 else (10, 30, 50, 70)
        seed(prices, start=START - timedelta(days=days))
    body = assert_success(post(payload), system, payload['job_id'])
    assert body.reason == 'no_confirmed_window'
    (rec,) = body.recommendations
    assert rec.is_fallback
    assert rec.estimated_cost_eur == pytest.approx(1.2)
    assert all(h.price_is_estimated for h in rec.hourly_costs)
    timeline = body.search_timelines[0].hours
    assert [h.price_eur_per_mwh for h in timeline] == pytest.approx([10, 30, 50, 70])
    assert all(h.price_is_estimated for h in timeline)


def test_confirmed_and_estimated_saved_together(system, seed, payload, post):
    seed((100, 80))
    seed((10, 20), start=START + timedelta(hours=2), estimated=True)
    body = assert_success(post(payload), system, payload['job_id'])
    assert {rec.is_fallback for rec in body.recommendations} == {False, True}
    assert sorted(rec.estimated_cost_eur for rec in body.recommendations) == pytest.approx([1.2, 9.6])


def test_baseline_estimated(system, seed, payload, post):
    seed((10,))
    seed((100, 80, 60), start=START + timedelta(hours=1), estimated=True)
    payload['baseline_start'] = (START + timedelta(hours=1)).isoformat()
    body = assert_success(post(payload), system, payload['job_id'])
    assert body.reason == 'baseline_estimated'
    assert body.recommendations[0].is_fallback
    assert not body.recommendations[0].hourly_costs[0].price_is_estimated


def test_no_prices_or_archive_returns_503_without_writes(system, payload, post):
    response = post(payload)
    assert response.status_code == 503
    assert ErrorResponse.model_validate(response.json()).error.code == 'data_unavailable'
    assert persisted(system, payload['job_id']) == []
    assert system.conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0] == 0


@pytest.mark.parametrize('auth', [None, 'Bearer wrong-token'])
def test_401_before_even_reading_invalid_json(system, auth):
    headers = {'Authorization': auth} if auth else {}
    response = system.client.post(PATH, content='{invalid', headers=headers)
    assert response.status_code == 401
    assert response.headers['www-authenticate'] == 'Bearer'
    assert ErrorResponse.model_validate(response.json()).error.code == 'unauthorized'
    assert system.conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0] == 0


@pytest.mark.parametrize('change', [
    {'duration_minutes': 0}, {'required_power_kw': -1}, {'allowed_zones': ['UNKNOWN']},
    {'required_power_kw': 100000}, {'preferred_datacenter_id': 'missing'},
    {'deadline': START.isoformat()},
])
def test_422_without_writes(system, payload, post, change):
    payload.update(change)
    response = post(payload)
    assert response.status_code == 422, response.text
    assert ErrorResponse.model_validate(response.json()).error.code == 'invalid_request'
    assert system.conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0] == 0
    assert system.conn.execute('SELECT COUNT(*) FROM recommendations').fetchone()[0] == 0


@pytest.mark.parametrize('existing', [False, True])
def test_sql_failure_rolls_back_job_and_first_recommendation(system, seed, payload, post, existing):
    seed((100, 80))
    seed((10, 20), start=START + timedelta(hours=2), estimated=True)
    if existing:
        assert_success(post(payload), system, payload['job_id'])
    before_job = system.conn.execute('SELECT * FROM jobs WHERE job_id=%s', (payload['job_id'],)).fetchall()
    before_recs = persisted(system, payload['job_id'])
    # Fail the SECOND INSERT in PostgreSQL, after a real first insert and job upsert.
    system.conn.execute('''CREATE FUNCTION reject_second() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN IF EXISTS (SELECT 1 FROM recommendations WHERE job_id=NEW.job_id
            AND calculated_at=NEW.calculated_at) THEN
            RAISE EXCEPTION 'injected test failure'; END IF; RETURN NEW; END $$''')
    system.conn.execute('''CREATE TRIGGER reject_second BEFORE INSERT ON recommendations
        FOR EACH ROW EXECUTE FUNCTION reject_second()''')
    payload['required_power_kw'] = 90
    response = post(payload)
    assert response.status_code == 500
    assert ErrorResponse.model_validate(response.json()).error.code == 'internal_error'
    assert system.conn.execute('SELECT * FROM jobs WHERE job_id=%s', (payload['job_id'],)).fetchall() == before_job
    assert persisted(system, payload['job_id']) == before_recs


def test_repeat_request_preserves_history(system, seed, payload, post):
    seed()
    first = assert_success(post(payload), system, payload['job_id']).recommendations[0]
    payload['required_power_kw'] = 50
    response = post(payload)
    assert response.status_code == 200
    second = RecommendationResponse.model_validate(response.json()).recommendations[0]
    assert second.recommendation_id != first.recommendation_id
    assert len(persisted(system, payload['job_id'])) == 2
    assert system.conn.execute('SELECT required_power_kw FROM jobs WHERE job_id=%s', (payload['job_id'],)).fetchone()[0] == 50


def test_bdd_1_helsinki_with_frankfurt_baseline(system, seed, post):
    start = datetime(2026, 11, 10, tzinfo=timezone.utc)
    for zone, price in [('FI', 22.5), ('SE3', 35), ('DE-LU', 145)]:
        seed((price,) * 8, zone=zone, start=start)
    for dc, temperature in [('FI-HELSINKI-01', 4), ('DE-FRANKFURT-01', 18)]:
        for i in range(8):
            system.conn.execute('''INSERT INTO open_meteo_forecast
                (datacenter_id,forecast_time,temperature_2m) VALUES (%s,%s,%s)''',
                (dc, start + timedelta(hours=i), temperature))
    payload = dict(job_id='job-spark-agg-771', duration_minutes=180,
                   required_power_kw=100, earliest_start=start.isoformat(),
                   deadline=(start + timedelta(hours=8)).isoformat(),
                   allowed_zones=['DE-LU', 'FI', 'SE3'])
    body = assert_success(post(payload), system, payload['job_id'])
    assert body.reason is None
    (rec,) = body.recommendations
    assert not rec.is_fallback
    assert rec.target_datacenter == 'FI-HELSINKI-01'
    assert rec.recommended_end <= start + timedelta(hours=8)
    assert rec.recommended_end - rec.recommended_start == timedelta(minutes=180)
    assert rec.baseline_cost_eur == pytest.approx(54.984)
    assert rec.estimated_cost_eur == pytest.approx(8.1)
    assert rec.estimated_savings_eur == pytest.approx(46.884)
    assert rec.estimated_savings_percent > 50
    assert all(not h.price_is_estimated for h in rec.hourly_costs)
    assert {t.target_datacenter for t in body.search_timelines} == {
        'FI-HELSINKI-01', 'DE-FRANKFURT-01', 'SE-STOCKHOLM-01'}
    assert system.conn.execute('SELECT preferred_datacenter_id,baseline_start FROM jobs WHERE job_id=%s',
                               (payload['job_id'],)).fetchone() == ('DE-FRANKFURT-01', start)


def test_bdd_2_impossible_deadline(system, post):
    payload = dict(job_id='job-invalid-sla-01', duration_minutes=300, required_power_kw=50,
                   earliest_start='2026-11-10T04:00:00Z', deadline='2026-11-10T06:00:00Z',
                   allowed_zones=['DE-LU', 'FI'])
    response = post(payload)
    assert response.status_code == 422
    error = ErrorResponse.model_validate(response.json()).error
    assert error.code == 'invalid_request'
    assert error.message == 'Invalid recommendation request'
    assert error.details
    assert system.conn.execute('SELECT COUNT(*) FROM jobs WHERE job_id=%s',
                               (payload['job_id'],)).fetchone()[0] == 0
    assert persisted(system, payload['job_id']) == []
