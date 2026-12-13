"""Run a native service and normalize its stdout and stderr to JSON Lines."""

import json
import re
import signal
import subprocess
import sys

from services.observability import log_event

_warning = re.compile(r"\[(warn|warning)\]|\bWARNING:", re.IGNORECASE)
_error = re.compile(r"\[(error|crit|alert|emerg)\]|\b(ERROR|FATAL|PANIC):", re.IGNORECASE)


def normalize(component, line):
    if line.startswith("{"):
        try:
            access = json.loads(line)
            if isinstance(access, dict) and "component" in access:
                return access
            status = access["status"]
            return log_event(
                component,
                "ERROR" if status >= 500 else "WARNING" if status >= 400 else "INFO",
                f'{access["method"]} {access["route"]} HTTP {status}',
                trace_id=access["trace_id"],
                elapsed_ms=access["request_time"] * 1000,
            )
        except (ValueError, KeyError, TypeError):
            pass
    level = "ERROR" if _error.search(line) else "WARNING" if _warning.search(line) else "INFO"
    return log_event(component, level, line)


def main(component, *command):
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as process:
        def forward(signum, _frame):
            if process.poll() is None:
                process.send_signal(signum)

        for shutdown_signal in (signal.SIGTERM, signal.SIGINT, signal.SIGQUIT):
            signal.signal(shutdown_signal, forward)
        for line in process.stdout:
            event = normalize(component, line.decode("utf-8", errors="replace").rstrip())
            print(json.dumps(event, ensure_ascii=False), flush=True)
        code = process.wait()
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
