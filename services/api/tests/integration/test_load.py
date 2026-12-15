"""Opt-in open-loop HTTP load: 50 RPS, real API/engine/PostgreSQL."""
import json
import math
import os
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import uvicorn

from .conftest import PATH, START, TOKEN, api


@pytest.mark.skipif(os.getenv('API_RUN_LOAD') != '1', reason='Opt in with API_RUN_LOAD=1')
def test_50_rps(system, seed, payload, tmp_path):
    # Unit integration guard blocks ALL HTTP. Here allow loopback transport only.
    # Restore a real transport from a freshly loaded module is unnecessary: use sockets
    # via the standard library for live HTTP, while the API HTTP guards stay active.
    import urllib.request

    for zone in ('FI', 'DE-LU', 'SE3'):
        seed(tuple(100 + (i % 7) for i in range(48)), zone=zone)
    for source, target in [('FI-HELSINKI-01', 'FI-HELSINKI-02'),
                           ('DE-FRANKFURT-01', 'DE-FRANKFURT-02')]:
        system.conn.execute('''INSERT INTO datacenters
            (datacenter_id,name,bidding_zone,latitude,longitude,base_pue,max_power_kw)
            SELECT %s,name,bidding_zone,latitude,longitude,base_pue,max_power_kw
            FROM datacenters WHERE datacenter_id=%s''', (target, source))
    # Normal-load fixture includes weather; missing-weather behaviour has its own tests.
    system.conn.execute('''INSERT INTO open_meteo_forecast
        (datacenter_id,forecast_time,temperature_2m)
        SELECT datacenter_id, %s::timestamptz + i * INTERVAL '1 hour', 10
        FROM datacenters CROSS JOIN generate_series(0,47) AS i''', (START,))
    payload['allowed_zones'] = ['FI', 'DE-LU', 'SE3']
    payload['deadline'] = (START + timedelta(hours=48)).isoformat()
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(api.app, lifespan='off', log_level='error', access_log=False))
    thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
    thread.start()
    try:
        until = time.monotonic() + 10
        while not server.started:
            assert thread.is_alive() and time.monotonic() < until, 'Load server did not start'
            time.sleep(.01)
        url = f'http://127.0.0.1:{port}{PATH}'
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def send(scheduled):
            body = {**payload, 'job_id': 'load-' + uuid4().hex}
            req = urllib.request.Request(url, data=json.dumps(body).encode(),
                headers={'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json'})
            try:
                with opener.open(req, timeout=10) as response:
                    result = json.load(response)
                    ok = response.status == 200 and result['job_id'] == body['job_id']
            except Exception:
                ok = False
            return (time.perf_counter() - scheduled) * 1000, ok

        for _ in range(10):
            assert send(time.perf_counter())[1], 'Warm-up request failed'
        duration = int(os.getenv('API_LOAD_SECONDS', '60'))
        assert duration >= 60, 'Acceptance measurement requires at least 60 seconds'
        count = duration * 50
        futures = []
        with ThreadPoolExecutor(max_workers=50) as workers:
            started = time.perf_counter()
            for i in range(count):
                scheduled = started + i / 50
                time.sleep(max(0, scheduled - time.perf_counter()))
                futures.append(workers.submit(send, scheduled))
            results = [f.result() for f in futures]
        times = sorted(ms for ms, _ in results)
        p95 = times[math.ceil(.95 * count) - 1]
        p99 = times[math.ceil(.99 * count) - 1]
        errors = sum(not ok for _, ok in results)
        report = dict(requests=count, target_rps=50, scheduled_seconds=duration,
            horizon_hours=48, datacenters=5, p95_ms=p95, p99_ms=p99, errors=errors,
            elapsed_seconds=time.perf_counter() - started,
            latency='scheduled arrival to complete HTTP response, including client queue')
        destination = Path(os.getenv('API_LOAD_REPORT', str(tmp_path / 'api-load.json')))
        destination.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report))
        assert errors == 0, report
        assert p95 <= 200, report
        assert p99 <= 350, report
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        sock.close()
        assert not thread.is_alive(), 'Load server did not stop'
