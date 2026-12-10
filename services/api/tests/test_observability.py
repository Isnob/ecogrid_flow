import json
import logging
from datetime import datetime

from services.observability import JsonFormatter, log_operation


def test_json_logs_keep_operation_trace_and_redact_credentials():
    formatter = JsonFormatter("etl-worker")
    record = logging.LogRecord(
        "etl",
        logging.WARNING,
        __file__,
        0,
        "Authorization: Bearer %s; GET /entsoe?securityToken=%s&documentType=A44",
        ("test-bearer", "test-token"),
        None,
    )

    with log_operation("operation-trace"):
        event = json.loads(formatter.format(record))

    assert datetime.fromisoformat(event["timestamp"]).utcoffset().total_seconds() == 0
    assert event["level"] == "WARNING"
    assert event["trace_id"] == "operation-trace"
    assert event["component"] == "etl-worker"
    assert event["execution_time_ms"] >= 0
    assert event["message"] == (
        "Authorization: Bearer [redacted]; GET /entsoe?securityToken=[redacted]&documentType=A44"
    )
