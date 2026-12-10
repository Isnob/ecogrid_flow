"""JSON Lines logging shared by the services and native process adapter."""

import json
import logging
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

_operation = ContextVar("operation", default=None)
_secrets = re.compile(r"(securityToken=|Bearer\s+)[^\s&\"';]+", re.IGNORECASE)


@contextmanager
def log_operation(trace_id=None):
    trace_id = trace_id or uuid4().hex
    token = _operation.set((trace_id, perf_counter()))
    try:
        yield trace_id
    finally:
        _operation.reset(token)


def log_event(component, level, message, *, trace_id=None, elapsed_ms=None):
    operation = _operation.get()
    if operation:
        operation_id, started = operation
        trace_id = trace_id or operation_id
        if elapsed_ms is None:
            elapsed_ms = (perf_counter() - started) * 1000
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "level": level,
        "trace_id": trace_id or uuid4().hex,
        "component": component,
        "execution_time_ms": round(elapsed_ms or 0, 3),
        "message": _secrets.sub(r"\1[redacted]", message),
    }


class JsonFormatter(logging.Formatter):
    def __init__(self, component):
        super().__init__()
        self.component = component

    def format(self, record):
        level = "ERROR" if record.levelno >= logging.ERROR else (
            "WARNING" if record.levelno >= logging.WARNING else "INFO"
        )
        return json.dumps(
            log_event(self.component, level, super().format(record)), ensure_ascii=False
        )


def configure_logging(component):
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(component))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    logging.captureWarnings(True)
