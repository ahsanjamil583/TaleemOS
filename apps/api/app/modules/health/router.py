from datetime import datetime, timezone

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.core.db import check_database_health
from app.modules.health.schemas import LivenessResponse, ReadinessResponse

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=LivenessResponse, operation_id="getHealthLive")
async def liveness(request: Request) -> LivenessResponse:
    settings = request.app.state.settings
    return LivenessResponse(
        status="ok",
        service="taleemos-api",
        environment=settings.app_env,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    operation_id="getHealthReady",
    responses={503: {"model": ReadinessResponse}},
)
async def readiness(request: Request) -> JSONResponse:
    settings = request.app.state.settings
    engine = request.app.state.db_engine
    db_ok, detail = await check_database_health(
        engine,
        include_error_type=settings.app_env.strip().lower() != "production",
    )
    now = datetime.now(timezone.utc)

    if db_ok:
        payload = ReadinessResponse(
            status="ready",
            service="taleemos-api",
            environment=settings.app_env,
            database="connected",
            detail=None,
            timestamp=now,
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=payload.model_dump(mode="json"))

    payload = ReadinessResponse(
        status="unavailable",
        service="taleemos-api",
        environment=settings.app_env,
        database="unavailable",
        detail=detail or "Database connection unavailable",
        timestamp=now,
    )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload.model_dump(mode="json"),
    )
