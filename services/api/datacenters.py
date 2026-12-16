"""Administrative access to the PostgreSQL datacenter registry."""

from fastapi import APIRouter, Depends, Request
from psycopg.rows import class_row

from .http import AuthenticatedRoute, bearer, error_response
from .schemas import DatacenterCreate, DatacenterResponse, DatacenterUpdate, ErrorResponse

DATACENTERS_PATH = "/api/v1/datacenters"
router = APIRouter(
    route_class=AuthenticatedRoute,
    dependencies=[Depends(bearer)],
    responses={status: {"model": ErrorResponse} for status in (401, 503, 500)},
    tags=["datacenters"],
)

COLUMNS = """datacenter_id, name, bidding_zone, latitude, longitude,
             base_pue, max_power_kw, is_active, created_at"""


def registry_rows(request: Request, statement: str, params: dict | None = None):
    with request.app.state.db.connection() as conn:
        with conn.cursor(row_factory=class_row(DatacenterResponse)) as cursor:
            return cursor.execute(statement, params).fetchall()


@router.get(DATACENTERS_PATH, response_model=list[DatacenterResponse])
def list_datacenters(request: Request):
    return registry_rows(request, f"SELECT {COLUMNS} FROM datacenters ORDER BY datacenter_id")


@router.post(
    DATACENTERS_PATH,
    status_code=201,
    response_model=DatacenterResponse,
    responses={status: {"model": ErrorResponse} for status in (409, 422)},
)
def create_datacenter(body: DatacenterCreate, request: Request):
    rows = registry_rows(
        request,
        f"""
        INSERT INTO datacenters (
            datacenter_id, name, bidding_zone, latitude, longitude, base_pue, max_power_kw, is_active
        ) VALUES (
            %(datacenter_id)s, %(name)s, %(bidding_zone)s, %(latitude)s, %(longitude)s,
            %(base_pue)s, %(max_power_kw)s, %(is_active)s
        )
        ON CONFLICT (datacenter_id) DO NOTHING
        RETURNING {COLUMNS}
        """,
        body.model_dump(),
    )
    if not rows:
        return error_response(409, "conflict", "Datacenter ID already exists")
    return rows[0]


@router.put(
    DATACENTERS_PATH,
    response_model=DatacenterResponse,
    responses={status: {"model": ErrorResponse} for status in (404, 422)},
)
def update_datacenter(body: DatacenterUpdate, request: Request):
    rows = registry_rows(
        request,
        f"""
        UPDATE datacenters SET
            name = %(name)s,
            bidding_zone = %(bidding_zone)s,
            latitude = %(latitude)s,
            longitude = %(longitude)s,
            base_pue = %(base_pue)s,
            max_power_kw = %(max_power_kw)s,
            is_active = %(is_active)s
        WHERE datacenter_id = %(datacenter_id)s
        RETURNING {COLUMNS}
        """,
        body.model_dump(),
    )
    if not rows:
        return error_response(404, "not_found", "Datacenter not found")
    return rows[0]
