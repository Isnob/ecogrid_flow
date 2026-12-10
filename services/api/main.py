"""FastAPI entry point for the recommendations service."""

import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from secrets import compare_digest

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.security import HTTPBearer
from psycopg import Error as DatabaseError
from psycopg_pool import ConnectionPool, PoolTimeout

from services.engine import contracts as engine
from services.observability import log_operation

from .data import InvalidRequest, ceil_hour, load_engine_request
from .persistence import save_recommendations
from .schemas import (
    ErrorCode,
    ErrorDetail,
    ErrorInfo,
    ErrorResponse,
    RecommendationRequest,
    RecommendationResponse,
    SearchTimeline,
    SearchTimelineHour,
)

logger = logging.getLogger(__name__)
RECOMMENDATIONS_PATH = "/api/v1/recommendations"
bearer = HTTPBearer(auto_error=False)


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


def error_response(
    status: int, code: ErrorCode, message: str, details: list[ErrorDetail] | None = None
) -> JSONResponse:
    error = ErrorResponse(error=ErrorInfo(code=code, message=message, details=details or []))
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse(status_code=status, content=error.model_dump(mode="json"), headers=headers)


class AuthenticatedRoute(APIRoute):
    """Authenticate before FastAPI reads or validates the JSON body."""

    def get_route_handler(self):
        handle_request = super().get_route_handler()

        async def authenticate(request: Request):
            request.state.received_at = datetime.now(timezone.utc)
            credentials = await bearer(request)
            token = request.app.state.api_token
            if not token or credentials is None or not compare_digest(
                credentials.credentials.encode(), token
            ):
                return error_response(401, "unauthorized", "Invalid or missing Bearer token")
            return await handle_request(request)

        return authenticate


app = FastAPI(title="EcoGrid Flow API", lifespan=lifespan)
recommendations_router = APIRouter(route_class=AuthenticatedRoute)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip() for origin in os.getenv(
            "API_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",") if origin.strip()
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def invalid_body(_request: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        ErrorDetail(
            field=".".join(map(str, error["loc"][1:])) or "body",
            message=error["msg"],
        )
        for error in exc.errors()
    ]
    return error_response(422, "invalid_request", "Invalid recommendation request", details)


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
