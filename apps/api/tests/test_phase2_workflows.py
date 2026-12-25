import time
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core.entitlements import SchoolEntitlements, require_module
from app.core.policy import require_permission, writable
from app.core.tenancy import TenantContext
from app.modules.auth.totp import (
    _hotp_value,
    decrypt_mfa_secret,
    encrypt_mfa_secret,
    generate_totp_secret,
    verify_totp_code,
)
from app.modules.rbac.router import _build_menu_items


def test_high03_totp_encrypt_verify_and_replay_block() -> None:
    """HIGH-03: TOTP secret encrypts at rest, verifies RFC 6238 code, and blocks replay."""
    app_key = "test-secret-key-at-least-16-chars"
    secret = generate_totp_secret()
    encrypted = encrypt_mfa_secret(secret, app_key)
    assert encrypted.startswith("enc1$")
    assert secret not in encrypted
    assert decrypt_mfa_secret(encrypted, app_key) == secret

    now = 1_760_000_000.0
    step = int(now // 30)
    code = _hotp_value(secret, step)

    ok, used_step = verify_totp_code(secret, code, now_ts=now)
    assert ok is True
    assert used_step == step

    # Replay in the same 30-second step must fail
    ok_replay, _ = verify_totp_code(secret, code, last_used_step=used_step, now_ts=now)
    assert ok_replay is False

    # Wrong code must fail
    ok_wrong, _ = verify_totp_code(secret, "000000" if code != "000000" else "111111", now_ts=now)
    assert ok_wrong is False


def test_med10_principal_menu_excludes_finance_and_payroll() -> None:
    """MED-10: Principal with setup.manage but no finance/payroll perms does not see those menus."""
    principal_perms = {
        "campuses.read",
        "setup.manage",
        "staff.read",
        "staff.manage",
        "students.read",
        "students.manage",
        "attendance.submit",
        "attendance.correct",
        "results.approve",
        "guardians.verify",
        "records.export",
        "audit.read",
    }
    paths = {
        m.path
        for m in _build_menu_items(
            "staff",
            principal_perms,
            frozenset({"core", "rbac", "attendance", "billing", "exams", "library", "transport"}),
        )
    }
    assert "/office/finance" not in paths
    assert "/office/payroll" not in paths
    assert "/principal" in paths


@pytest.mark.anyio
async def test_high05_require_permission_passes_campus_id_from_request() -> None:
    """HIGH-05: require_permission forwards campus_id from path/query to has_permission."""
    dep = require_permission("students.read")
    campus_id = uuid.uuid4()
    tenant = TenantContext(
        school_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        membership_id=uuid.uuid4(),
        context_type="staff",
    )
    mock_request = MagicMock()
    mock_request.method = "GET"
    mock_request.path_params = {}
    mock_request.query_params = {"campus_id": str(campus_id)}

    with patch("app.core.policy.has_permission", new=AsyncMock(return_value=False)) as mock_has:
        with pytest.raises(HTTPException) as exc:
            await dep(mock_request, (AsyncMock(), tenant))
        assert exc.value.status_code == 403
        mock_has.assert_awaited_once()
        assert mock_has.call_args.kwargs["campus_id"] == campus_id


@pytest.mark.anyio
async def test_med06_suspended_school_blocks_writes() -> None:
    """MED-06: writable() raises 403 when school.status is suspended."""
    mock_db = AsyncMock()
    mock_db.scalar = AsyncMock(return_value="suspended")
    with pytest.raises(HTTPException) as exc:
        await writable(mock_db, uuid.uuid4())
    assert exc.value.status_code == 403
    assert "read-only" in exc.value.detail


@pytest.mark.anyio
async def test_med11_require_module_blocks_disabled_billing() -> None:
    """MED-11: require_module('billing') rejects 403 when billing is not enabled."""
    dep = require_module("billing")
    tenant = TenantContext(
        school_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        membership_id=uuid.uuid4(),
        context_type="staff",
    )
    entitlements = SchoolEntitlements(
        subscription_status="active",
        plan_code="starter",
        plan_modules=frozenset({"core", "rbac", "attendance"}),
        enabled_modules=frozenset({"core", "rbac", "attendance"}),
        max_students=200,
        max_campuses=1,
    )
    with patch("app.core.entitlements.get_school_entitlements", new=AsyncMock(return_value=entitlements)):
        with pytest.raises(HTTPException) as exc:
            await dep((AsyncMock(), tenant))
        assert exc.value.status_code == 403
        assert "billing" in exc.value.detail
