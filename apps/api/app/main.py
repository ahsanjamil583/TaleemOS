import asyncio
from contextlib import asynccontextmanager
import logging
import sys

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import Settings, get_settings
from app.core.correlation import RequestCorrelationMiddleware
from app.core.db import create_db_engine, create_session_factory
from app.core.entitlements import require_module
from app.modules.admissions.router import router as admissions_router
from app.modules.approvals.router import router as approvals_router
from app.modules.attendance.router import router as attendance_router
from app.modules.auth.profile import router as profile_router
from app.modules.auth.router import router as auth_router
from app.modules.communications.router import router as communications_router
from app.modules.conduct.router import router as conduct_router
from app.modules.dashboards.router import router as dashboards_router
from app.modules.documents.router import router as documents_router
from app.modules.exams.router import router as exams_router
from app.modules.files.router import router as files_router
from app.modules.finance.router import hooks_router as payment_hooks_router, router as finance_router
from app.modules.forms.router import router as forms_router
from app.modules.guardians.router import router as guardians_router
from app.modules.health.router import router as health_router
from app.modules.homework.router import router as homework_router
from app.modules.imports.ocr_router import router as ocr_router
from app.modules.imports.router import router as imports_router
from app.modules.notifications.messages import router as messages_router
from app.modules.notifications.router import router as notifications_router
from app.modules.operations.router import router as operations_router
from app.modules.payroll.router import router as payroll_router
from app.modules.pilot.router import router as pilot_router
from app.modules.planning.router import router as planning_router
from app.modules.platform.router import platform_router, school_subscription_router
from app.modules.rbac.router import (
    router as rbac_router,
    staff_invite_public_router,
)
from app.modules.registration.router import (
    operator_router as registration_operator_router,
    public_router as registration_public_router,
)
from app.modules.rollover.router import router as rollover_router
from app.modules.setup.router import router as setup_router
from app.modules.staff.router import router as staff_router
from app.modules.staff_ops.router import router as staff_ops_router
from app.modules.students.router import router as students_router
from app.modules.tenancy.router import router as tenancy_router
from app.modules.timetable.router import router as timetable_router


logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach baseline HTTP security headers to all API responses."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains; preload"
        )
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        return response


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the TaleemOS FastAPI application."""
    resolved_settings = settings or get_settings()
    if (
        resolved_settings.allow_dev_verification_codes
        and resolved_settings.app_env.strip().lower() == "production"
    ):
        # It puts secret codes on the screen, so a warning is not enough.
        raise RuntimeError("Set ALLOW_DEV_VERIFICATION_CODES=false to start in production.")
    engine = create_db_engine(resolved_settings, use_runtime_url=True)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if sys.platform == "win32" and resolved_settings.app_env != "test":
            loop = asyncio.get_running_loop()
            if type(loop).__name__ == "ProactorEventLoop":
                raise RuntimeError(
                    "psycopg async cannot run on Windows ProactorEventLoop; "
                    "start the API with `python run.py` or `uvicorn ... --reload`."
                )
        if resolved_settings.allow_test_mfa_fallback:
            logger.warning(
                "ALLOW_TEST_MFA_FALLBACK is enabled — test MFA fallback code is active! Disable in production."
            )
        if resolved_settings.app_env == "production":
            if not resolved_settings.cookie_secure:
                logger.warning("COOKIE_SECURE is False in production — set COOKIE_SECURE=true.")
        yield
        await app.state.db_engine.dispose()

    app = FastAPI(
        title="TaleemOS API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.db_engine = engine
    app.state.db_session_factory = session_factory

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestCorrelationMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Family-Verification-Pending"],
    )

    app.include_router(admissions_router, prefix="/api/v1")
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(profile_router, prefix="/api/v1")
    app.include_router(platform_router, prefix="/api/v1")
    app.include_router(school_subscription_router, prefix="/api/v1")
    app.include_router(registration_public_router, prefix="/api/v1")
    app.include_router(registration_operator_router, prefix="/api/v1")
    app.include_router(rbac_router, prefix="/api/v1")
    app.include_router(staff_invite_public_router, prefix="/api/v1")
    app.include_router(rollover_router, prefix="/api/v1")
    app.include_router(setup_router, prefix="/api/v1")
    app.include_router(staff_router, prefix="/api/v1")
    app.include_router(students_router, prefix="/api/v1")
    app.include_router(guardians_router, prefix="/api/v1")
    app.include_router(
        attendance_router,
        prefix="/api/v1",
        dependencies=[Depends(require_module("attendance"))],
    )
    app.include_router(homework_router, prefix="/api/v1")
    app.include_router(communications_router, prefix="/api/v1")
    app.include_router(conduct_router, prefix="/api/v1")
    app.include_router(dashboards_router, prefix="/api/v1")
    app.include_router(documents_router, prefix="/api/v1")
    app.include_router(
        exams_router,
        prefix="/api/v1",
        dependencies=[Depends(require_module("exams"))],
    )
    # Before imports_router, whose /imports/{batch_id} would capture /imports/ocr.
    app.include_router(ocr_router, prefix="/api/v1")
    app.include_router(imports_router, prefix="/api/v1")
    app.include_router(notifications_router, prefix="/api/v1")
    app.include_router(messages_router, prefix="/api/v1")
    app.include_router(operations_router, prefix="/api/v1")
    app.include_router(payroll_router, prefix="/api/v1")
    app.include_router(pilot_router, prefix="/api/v1")
    app.include_router(planning_router, prefix="/api/v1")
    app.include_router(approvals_router, prefix="/api/v1")
    app.include_router(files_router, prefix="/api/v1")
    app.include_router(
        finance_router,
        prefix="/api/v1",
        dependencies=[Depends(require_module("billing"))],
    )
    app.include_router(payment_hooks_router, prefix="/api/v1")
    app.include_router(forms_router, prefix="/api/v1")
    app.include_router(staff_ops_router, prefix="/api/v1")
    app.include_router(timetable_router, prefix="/api/v1")
    app.include_router(tenancy_router, prefix="/api/v1")

    def custom_openapi():
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title,
            version=app.version,
            description=app.description,
            routes=app.routes,
        )
        components = schema.setdefault("components", {})
        security_schemes = components.setdefault("securitySchemes", {})
        security_schemes["cookieAuth"] = {
            "type": "apiKey",
            "in": "cookie",
            "name": "taleemos_session",
        }
        security_schemes["csrfToken"] = {
            "type": "apiKey",
            "in": "header",
            "name": "X-CSRF-Token",
        }
        schema["security"] = [{"cookieAuth": []}]
        app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
    return app


app = create_app()
