"""Entrypoint used by the API container."""

import uvicorn

from services.observability import configure_logging


if __name__ == "__main__":
    configure_logging("api")
    uvicorn.run("services.api.main:app", host="0.0.0.0", port=8000, log_config=None, access_log=False)
