"""Real PostgreSQL and API lifespan, isolated from application data."""
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
import psycopg
import pytest
import requests
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg_pool import ConnectionPool

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from services.api import main as api  # noqa: E402

START = datetime(2026, 11, 3, 10, tzinfo=timezone.utc)
PATH = '/api/v1/recommendations'
TOKEN = 'integration-test-token'


@pytest.fixture
def system(monkeypatch):
    dsn = os.getenv('API_TEST_DSN') or os.getenv('DQ_TEST_DSN')
    if not dsn:
        pytest.skip('Set API_TEST_DSN or DQ_TEST_DSN to a disposable PostgreSQL database')
    schema = 'api_test_' + uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
        try:
            conn.execute(sql.SQL('SET search_path TO {}').format(sql.Identifier(schema)))
            conn.execute((ROOT / 'infra/db/init.sql').read_text(encoding='utf-8-sig'))
            monkeypatch.setenv('API_TOKEN', TOKEN)

            def real_pool(**kwargs):
                # Only redirect connection settings; SQL, transactions and engine are real.
                kwargs['kwargs'] = {'options': f'-c search_path={schema} -c timezone=UTC'}
                return ConnectionPool(conninfo=dsn, **kwargs)

            monkeypatch.setattr(api, 'ConnectionPool', real_pool)
            outbound = []

            def forbidden(*args, **kwargs):
                outbound.append((repr(args), repr(kwargs)))
                raise AssertionError('API must not contact external HTTP services')

            monkeypatch.setattr(requests.sessions.Session, 'request', forbidden)
            monkeypatch.setattr(httpx.HTTPTransport, 'handle_request', forbidden)
            monkeypatch.setattr(httpx.AsyncHTTPTransport, 'handle_async_request', forbidden)
            original_open = urllib.request.OpenerDirector.open

            def guard_open(opener, request, *args, **kwargs):
                url = request.full_url if hasattr(request, 'full_url') else str(request)
                # Only the load generator may use its own loopback HTTP server.
                if os.getenv('API_RUN_LOAD') == '1' and url.startswith('http://127.0.0.1:'):
                    return original_open(opener, request, *args, **kwargs)
                return forbidden(url, *args, **kwargs)

            monkeypatch.setattr(urllib.request.OpenerDirector, 'open', guard_open)
            with TestClient(api.app) as client:
                api.app.state.db.wait(timeout=10)
                yield SimpleNamespace(conn=conn, client=client, outbound=outbound)
            assert not outbound, f'Unexpected external requests: {outbound}'
        finally:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


@pytest.fixture
def payload():
    return dict(job_id='api-' + uuid4().hex, duration_minutes=60, required_power_kw=100,
                earliest_start=START.isoformat(), deadline=(START + timedelta(hours=4)).isoformat(),
                allowed_zones=['FI'], preferred_datacenter_id='FI-HELSINKI-01')


@pytest.fixture
def seed(system):
    def insert(prices=(100, 80, 40, 60), zone='FI', start=START, estimated=False):
        for i, price in enumerate(prices):
            t = start + timedelta(hours=i)
            system.conn.execute('''INSERT INTO entsoe_day_ahead_prices
                (bidding_zone,period_start,period_end,resolution,price,imputation_method)
                VALUES (%s,%s,%s,'PT60M',%s,%s)''',
                (zone, t, t + timedelta(hours=1), price, 'boundary_mean' if estimated else None))
    return insert


@pytest.fixture
def post(system):
    def send(payload, **kwargs):
        return system.client.post(PATH, json=payload, headers={'Authorization': f'Bearer {TOKEN}'}, **kwargs)
    return send
