import uuid
from contextvars import ContextVar

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

_REQUEST_ID_CTX: ContextVar[str | None] = ContextVar("taleemos_request_id", default=None)


def get_current_request_id() -> str | None:
    return _REQUEST_ID_CTX.get()


class RequestCorrelationMiddleware(BaseHTTPMiddleware):
    """Attach or propagate X-Request-ID across request logs and outbox events."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get("X-Request-ID", "").strip()
        request_id = incoming[:64] if incoming else str(uuid.uuid4())
        request.state.request_id = request_id
        token = _REQUEST_ID_CTX.set(request_id)
        try:
            response = await call_next(request)
        finally:
            _REQUEST_ID_CTX.reset(token)
        response.headers["X-Request-ID"] = request_id
        return response
