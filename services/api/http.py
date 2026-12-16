"""Shared HTTP errors and authentication for protected API routes."""

from datetime import datetime, timezone
from secrets import compare_digest

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.security import HTTPBearer

from .schemas import ErrorCode, ErrorDetail, ErrorInfo, ErrorResponse

bearer = HTTPBearer(auto_error=False)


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
