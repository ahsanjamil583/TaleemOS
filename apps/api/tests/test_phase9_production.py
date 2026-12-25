import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.modules.files.models import RetentionPolicy
from app.modules.files.retention import enforce_retention_policies
from scripts.verify_restore_counts import (
    FINANCIAL_CHECKSUM_QUERIES,
    _fetch_counts_and_checksums,
)


def test_med26_restore_verification_covers_all_domain_tables_and_checksums() -> None:
    """MED-26: restore verification must discover all domain tables and financial checksums."""
    settings = get_settings()
    counts, checksums = _fetch_counts_and_checksums(settings.database_url)

    assert len(counts) > 125
    for critical_table in (
        "students",
        "enrolments",
        "attendance_marks",
        "fee_invoices",
        "fee_payments",
        "score_entries",
    ):
        assert critical_table in counts

    for fin_table, _ in FINANCIAL_CHECKSUM_QUERIES:
        assert fin_table in checksums
        assert len(checksums[fin_table]) == 2


@pytest.mark.anyio
async def test_med28_enforce_retention_policies_deletes_expired_exports_and_audits() -> None:
    """MED-28: enforce_retention_policies deletes expired export_jobs and logs retention.enforced."""
    policy = RetentionPolicy(
        id=uuid.uuid4(),
        school_id=uuid.uuid4(),
        category="export_jobs",
        retention_days=30,
        updated_at=datetime.now(timezone.utc) - timedelta(days=1),
    )

    list_session = AsyncMock()
    list_session.scalars = AsyncMock(return_value=MagicMock(all=MagicMock(return_value=[policy])))

    exec_session = AsyncMock()
    exec_session.execute = AsyncMock(return_value=MagicMock(rowcount=4))
    exec_session.add = MagicMock()
    exec_session.flush = AsyncMock()
    exec_session.begin = MagicMock()
    exec_session.begin.return_value.__aenter__ = AsyncMock(return_value=None)
    exec_session.begin.return_value.__aexit__ = AsyncMock(return_value=False)

    sessions = [list_session, exec_session]

    def _factory():
        ctx = MagicMock()
        s = sessions.pop(0)
        ctx.__aenter__ = AsyncMock(return_value=s)
        ctx.__aexit__ = AsyncMock(return_value=False)
        return ctx

    stats = await enforce_retention_policies(_factory, enforce_runtime_role=False)  # type: ignore[arg-type]
    assert stats["policies_checked"] == 1
    assert stats["export_jobs_deleted"] == 4
    exec_session.add.assert_called_once()


def test_openapi_declares_security_schemes_and_hsts_preload() -> None:
    """OpenAPI document declares cookieAuth & csrfToken; responses include HSTS preload."""
    app = create_app()
    schema = app.openapi()
    schemes = schema.get("components", {}).get("securitySchemes", {})
    assert "cookieAuth" in schemes
    assert schemes["cookieAuth"]["in"] == "cookie"
    assert schemes["cookieAuth"]["name"] == "taleemos_session"
    assert "csrfToken" in schemes
    assert schemes["csrfToken"]["in"] == "header"
    assert schemes["csrfToken"]["name"] == "X-CSRF-Token"

    client = TestClient(app)
    resp = client.get("/api/v1/health/live")
    assert resp.status_code == 200
    assert "preload" in resp.headers.get("Strict-Transport-Security", "")
