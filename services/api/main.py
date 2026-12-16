"""FastAPI entry point for recommendations and administration."""

import logging
import os
import re
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from psycopg import Error as DatabaseError
from psycopg import OperationalError
from psycopg_pool import ConnectionPool, PoolTimeout

from services.engine import contracts as engine
from services.observability import log_operation

from .data import InvalidRequest, ceil_hour, load_engine_request
from .datacenters import DATACENTERS_PATH, router as datacenters_router
from .http import AuthenticatedRoute, bearer, error_response
from .persistence import save_recommendations
from .schemas import (
    ErrorDetail,
    ErrorResponse,
    RecommendationRequest,
    RecommendationResponse,
    SearchTimeline,
    SearchTimelineHour,
)

logger = logging.getLogger(__name__)
RECOMMENDATIONS_PATH = "/api/v1/recommendations"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.api_token = os.getenv("API_TOKEN", "").encode()
    pool = ConnectionPool(
        kwargs={
            "host": os.getenv("POSTGRES_HOST", "localhost"),
            "port": os.getenv("POSTGRES_PORT", "5432"),
            "dbname": os.getenv("POSTGRES_DB", "ecogrid"),
            "user": os.getenv("POSTGRES_USER", "ecogrid"),
            "password": os.getenv("POSTGRES_PASSWORD", "ecogrid_dev_password"),
            "connect_timeout": 2,
            "options": "-c timezone=UTC",
        },
        min_size=1,
        max_size=5,
        timeout=2,
        open=False,
    )
    pool.open()
    app.state.db = pool
    try:
        yield
    finally:
        pool.close()


app = FastAPI(title="EcoGrid Flow API", lifespan=lifespan)
recommendations_router = APIRouter(route_class=AuthenticatedRoute)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip() for origin in os.getenv(
            "API_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",") if origin.strip()
    ],
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def invalid_body(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        ErrorDetail(
            field=".".join(map(str, error["loc"][1:])) or "body",
            message=error["msg"],
        )
        for error in exc.errors()
    ]
    route = request.scope.get("route")
    message = (
        "Invalid datacenter request" if getattr(route, "path", None) == DATACENTERS_PATH
        else "Invalid recommendation request"
    )
    return error_response(422, "invalid_request", message, details)


@app.exception_handler(PoolTimeout)
@app.exception_handler(OperationalError)
async def database_unavailable(_request: Request, _exc: Exception) -> JSONResponse:
    return error_response(503, "data_unavailable", "Database is unavailable")


@app.exception_handler(DatabaseError)
async def database_failed(_request: Request, exc: DatabaseError) -> JSONResponse:
    logger.error("Database operation failed", exc_info=exc)
    return error_response(500, "internal_error", "Database operation failed")


@app.get("/health", responses={503: {"model": ErrorResponse}})
def health(request: Request):
    try:
        with request.app.state.db.connection() as conn:
            conn.execute("SELECT 1")
    except (DatabaseError, PoolTimeout):
        return error_response(503, "data_unavailable", "Database is unavailable")
    return {"status": "ok"}


@recommendations_router.post(
    RECOMMENDATIONS_PATH,
    response_model=RecommendationResponse,
    responses={status: {"model": ErrorResponse} for status in (401, 422, 503, 500)},
    dependencies=[Depends(bearer)],  # Publishes the Bearer scheme in OpenAPI.
)
def post_recommendations(body: RecommendationRequest, request: Request):
    try:
        with request.app.state.db.connection() as conn:
            engine_request = load_engine_request(conn, body, request.state.received_at)
            result = engine.recommend(engine_request)
            if result.reason == "data_unavailable":
                return error_response(
                    503, "data_unavailable", "Not enough price data to calculate a recommendation"
                )
            timelines = build_search_timelines(engine_request)
            response = RecommendationResponse(
                job_id=body.job_id,
                recommendations=save_recommendations(conn, engine_request, result),
                search_timelines=timelines,
                reason=result.reason,
            )
        return response
    except InvalidRequest as exc:
        return error_response(422, "invalid_request", "Invalid recommendation request", [exc.detail])
    except Exception:
        logger.exception("Recommendation request failed")
        return error_response(500, "internal_error", "Could not calculate or save recommendations")


def build_search_timelines(request: engine.EngineRequest) -> list[SearchTimeline]:
    first_candidate = ceil_hour(request.earliest_start)
    timelines = []
    for dc in request.datacenters:
        hours = [
            SearchTimelineHour(**hour.model_dump())
            for hour in dc.hours if first_candidate <= hour.timestamp < request.deadline
        ]
        if hours:
            timelines.append(SearchTimeline(target_datacenter=dc.datacenter_id, hours=hours))
    return timelines


app.include_router(recommendations_router)
app.include_router(datacenters_router)


@app.middleware("http")
async def log_request(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", "")
    with log_operation(request_id if re.fullmatch(r"[a-f0-9]{32}", request_id) else None) as trace_id:
        response = await call_next(request)
        response.headers["X-Request-ID"] = trace_id
        level = logging.ERROR if response.status_code >= 500 else (
            logging.WARNING if response.status_code >= 400 else logging.INFO
        )
        route = getattr(request.scope.get("route"), "path", "-")
        logger.log(level, "%s %s HTTP %s", request.method, route, response.status_code)
    return response
