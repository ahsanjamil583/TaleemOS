import uuid
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.config import get_settings
from app.core.db import create_db_engine, create_session_factory
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.policy import require_permission
from app.core.tenancy import (
    TenantContext,
    get_authenticated_user_id,
    resolve_school_membership,
)
from app.main import create_app
from app.modules.attendance.router import submit_section_register
from app.modules.attendance.schemas import MarkSubmitInput, RegisterSubmitRequest
from app.modules.files.models import AuditEvent
from app.modules.platform.router import require_platform_operator


def test_authorization_matrix_unauthenticated_returns_401() -> None:
    """Protected platform and school endpoints must reject unauthenticated requests with 401."""
    app = create_app()
    client = TestClient(app)
    school_id = uuid.uuid4()

    for path in (
        "/api/v1/platform/schools",
        f"/api/v1/schools/{school_id}/students",
        f"/api/v1/schools/{school_id}/audit-events",
    ):
        resp = client.get(path)
        assert resp.status_code == 401, f"Expected 401 for {path}, got {resp.status_code}"


@pytest.mark.anyio
async def test_authorization_matrix_guardian_and_missing_perm_blocked() -> None:
    """Guardian context and staff lacking permission must receive 403 Forbidden."""
    guardian_actor = TenantContext(
        school_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        membership_id=uuid.uuid4(),
        context_type="guardian",
    )
    staff_actor = TenantContext(
        school_id=guardian_actor.school_id,
        user_id=uuid.uuid4(),
        membership_id=uuid.uuid4(),
        context_type="staff",
    )

    mock_db = AsyncMock()
    mock_db.scalar = AsyncMock(return_value="active")
    # Permission query returns only attendance.read
    mock_result = MagicMock()
    mock_result.all.return_value = [(None, "attendance.read", None, None)]
    mock_result.first.return_value = None
    mock_db.execute = AsyncMock(return_value=mock_result)

    mock_request = MagicMock()
    mock_request.path_params = {}
    mock_request.query_params = {}
    mock_request.state = MagicMock(
        auth_session=MagicMock(mfa_verified=True),
        school_entitlements=None,
    )

    # Guardian blocked on staff permission
    dep_students_read = require_permission("students.read")
    with pytest.raises(HTTPException) as exc_g:
        await dep_students_read(request=mock_request, tenant_db=(mock_db, guardian_actor))
    assert exc_g.value.status_code == 403

    # Staff without audit.read blocked
    dep_audit_read = require_permission("audit.read")
    with pytest.raises(HTTPException) as exc_s:
        await dep_audit_read(request=mock_request, tenant_db=(mock_db, staff_actor))
    assert exc_s.value.status_code == 403

    # Staff with attendance.read allowed
    dep_att_read = require_permission("attendance.read")
    session_out, actor_out = await dep_att_read(request=mock_request, tenant_db=(mock_db, staff_actor))
    assert session_out is mock_db
    assert actor_out == staff_actor


@pytest.mark.anyio
async def test_authorization_matrix_non_platform_operator_blocked() -> None:
    """Non-platform operator must receive 403 from require_platform_operator."""
    platform_sess = MagicMock(audience="platform")

    non_op = MagicMock(is_platform_operator=False)
    with pytest.raises(HTTPException) as exc:
        await require_platform_operator(verified=(platform_sess, non_op))
    assert exc.value.status_code == 403

    op = MagicMock(is_platform_operator=True)
    assert await require_platform_operator(verified=(platform_sess, op)) is op

    # Hybrid auth: the operator flag alone is no longer enough. A session minted
    # at the ordinary school login must not reach platform endpoints.
    school_sess = MagicMock(audience="school")
    with pytest.raises(HTTPException) as exc:
        await require_platform_operator(verified=(school_sess, op))
    assert exc.value.status_code == 403
    assert "platform administrator page" in exc.value.detail


@pytest.mark.anyio
async def test_idempotency_receipt_replay_and_conflict_on_postgres() -> None:
    """Idempotency receipts replay identical payloads and raise 409 on altered payloads in PostgreSQL."""
    settings = get_settings()
    engine = create_db_engine(settings)
    school_id = uuid.uuid4()
    user_id = uuid.uuid4()

    try:
        async with engine.connect() as conn:
            trans = await conn.begin()
            try:
                await conn.execute(
                    text(
                        "INSERT INTO schools (id, slug, name, status, timezone, locale) "
                        "VALUES (:sid, :slug, 'Idem School', 'active', 'Asia/Karachi', 'en')"
                    ),
                    {"sid": school_id, "slug": f"idem-{school_id.hex[:8]}"},
                )
                await conn.execute(
                    text(
                        "INSERT INTO users (id, email, full_name, account_state, is_platform_operator) "
                        "VALUES (:uid, :email, 'Idem User', 'active', false)"
                    ),
                    {"uid": user_id, "email": f"idem-{user_id.hex[:8]}@example.test"},
                )

                session = AsyncSession(bind=conn, expire_on_commit=False)
                await session.execute(
                    text("SELECT set_config('app.current_school_id', :sid, true)"),
                    {"sid": str(school_id)},
                )

                payload_a = {"amount": 5000, "note": "Term 1"}
                payload_b = {"amount": 5000, "note": "Term 1"}  # same content
                payload_altered = {"amount": 9000, "note": "Term 1"}

                hash_a = compute_request_hash(payload_a)
                hash_b = compute_request_hash({"note": "Term 1", "amount": 5000})
                assert hash_a == hash_b

                first = await check_idempotency_receipt(
                    session,
                    school_id=school_id,
                    actor_user_id=user_id,
                    operation="finance.record_payment",
                    idempotency_key="key-001",
                    request_hash=hash_a,
                )
                assert first is None

                await store_idempotency_receipt(
                    session,
                    school_id=school_id,
                    actor_user_id=user_id,
                    operation="finance.record_payment",
                    idempotency_key="key-001",
                    request_hash=hash_a,
                    response_status=201,
                    response_body={"payment_id": "p-1"},
                )

                replay = await check_idempotency_receipt(
                    session,
                    school_id=school_id,
                    actor_user_id=user_id,
                    operation="finance.record_payment",
                    idempotency_key="key-001",
                    request_hash=compute_request_hash(payload_b),
                )
                assert replay is not None
                assert replay.response_status == 201
                assert replay.response_body == {"payment_id": "p-1"}

                with pytest.raises(HTTPException) as exc:
                    await check_idempotency_receipt(
                        session,
                        school_id=school_id,
                        actor_user_id=user_id,
                        operation="finance.record_payment",
                        idempotency_key="key-001",
                        request_hash=compute_request_hash(payload_altered),
                    )
                assert exc.value.status_code == 409
            finally:
                await trans.rollback()
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_optimistic_concurrency_returns_409_with_current_version() -> None:
    """Submitting attendance with stale expected_version returns 409 and current_version."""
    school_id = uuid.uuid4()
    section_id = uuid.uuid4()
    actor = TenantContext(
        school_id=school_id,
        user_id=uuid.uuid4(),
        membership_id=uuid.uuid4(),
        context_type="staff",
    )

    mock_session = AsyncMock()
    # 1st scalar: _assert_section_access -> section exists; 2nd scalar: existing AttendanceRegister(version=3)
    section_obj = MagicMock(id=section_id, campus_id=uuid.uuid4())
    existing_register = MagicMock(version=3)
    mock_session.scalar = AsyncMock(side_effect=[section_obj, existing_register])
    perm_res = MagicMock()
    perm_res.all.return_value = [(None, "setup.manage", None, None)]
    mock_session.execute = AsyncMock(return_value=perm_res)

    body = RegisterSubmitRequest(
        section_id=section_id,
        date=date(2026, 12, 25),
        slot="morning",
        expected_version=1,
        roster_version=1,
        marks=[MarkSubmitInput(enrolment_id=uuid.uuid4(), status="P")],
    )
    resp = await submit_section_register(
        body=body,
        idempotency_key=None,
        tenant_db=(mock_session, actor),
    )
    assert resp.status_code == 409
    assert b'"current_version":3' in resp.body
    assert b'"REGISTER_CHANGED"' in resp.body


@pytest.mark.anyio
async def test_resolve_school_membership_prefers_staff_and_records_audit_in_postgres() -> None:
    """LOW-04 + audit integration: resolve_school_membership prefers staff over guardian in PostgreSQL."""
    settings = get_settings()
    engine = create_db_engine(settings)
    school_id = uuid.uuid4()
    user_id = uuid.uuid4()

    try:
        async with engine.connect() as conn:
            trans = await conn.begin()
            try:
                await conn.execute(
                    text(
                        "INSERT INTO schools (id, slug, name, status, timezone, locale) "
                        "VALUES (:sid, :slug, 'Dual Role School', 'active', 'Asia/Karachi', 'en')"
                    ),
                    {"sid": school_id, "slug": f"dual-{school_id.hex[:8]}"},
                )
                await conn.execute(
                    text(
                        "INSERT INTO users (id, email, full_name, account_state, is_platform_operator) "
                        "VALUES (:uid, :email, 'Dual Role User', 'active', false)"
                    ),
                    {"uid": user_id, "email": f"dual-{user_id.hex[:8]}@example.test"},
                )
                # Insert guardian first (earlier created_at), then staff
                await conn.execute(
                    text(
                        "INSERT INTO memberships (id, school_id, user_id, context_type, status) "
                        "VALUES (:gid, :sid, :uid, 'guardian', 'active'), "
                        "(:stid, :sid, :uid, 'staff', 'active')"
                    ),
                    {
                        "gid": uuid.uuid4(),
                        "stid": uuid.uuid4(),
                        "sid": school_id,
                        "uid": user_id,
                    },
                )

                session = AsyncSession(bind=conn, expire_on_commit=False)
                # Unspecified context_type must deterministically pick staff
                ctx_default = await resolve_school_membership(
                    session,
                    user_id=user_id,
                    school_id=school_id,
                    use_runtime_role=False,
                )
                assert ctx_default.context_type == "staff"

                # Explicit guardian request resolves guardian
                ctx_guardian = await resolve_school_membership(
                    session,
                    user_id=user_id,
                    school_id=school_id,
                    context_type="guardian",
                    use_runtime_role=False,
                )
                assert ctx_guardian.context_type == "guardian"

                # Audit event writes and reads cleanly under tenant scope
                await record_audit_event(
                    session,
                    school_id=school_id,
                    actor_user_id=user_id,
                    actor_context="staff",
                    action="phase5.integration_test",
                    target_type="school",
                    target_id=str(school_id),
                    metadata={"verified": True, "secret": "should-redact"},
                )
                await session.flush()
                saved = await session.scalar(
                    select(AuditEvent).where(
                        AuditEvent.school_id == school_id,
                        AuditEvent.action == "phase5.integration_test",
                    )
                )
                assert saved is not None
                assert saved.metadata_json == {"verified": True, "secret": "[REDACTED]"}
            finally:
                await trans.rollback()
    finally:
        await engine.dispose()
