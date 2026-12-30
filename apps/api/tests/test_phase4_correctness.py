import uuid
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.core.tenancy import TenantContext
from app.modules.auth.adapter import LocalTestIdentityAdapter
from app.modules.planning.schemas import WeeklySummaryDraftRequest
from app.modules.planning.service import draft_weekly_summary
from app.modules.platform.router import create_platform_school
from app.modules.platform.schemas import PlatformSchoolCreateRequest


@pytest.mark.anyio
async def test_bug03_weekly_summary_filters_homework_and_scores_by_week() -> None:
    """BUG-03: draft_weekly_summary must include week_start/week_end filters on homework and scores."""
    captured_sql: list[str] = []

    async def _fake_scalars(stmt):
        captured_sql.append(str(stmt))
        return []

    mock_db = AsyncMock()
    mock_db.scalars = AsyncMock(side_effect=_fake_scalars)
    mock_db.scalar = AsyncMock(return_value=None)
    mock_db.add = MagicMock()
    mock_db.flush = AsyncMock()

    actor = TenantContext(
        school_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        membership_id=uuid.uuid4(),
        context_type="staff",
    )
    body = WeeklySummaryDraftRequest(
        student_id=uuid.uuid4(),
        week_start=date(2026, 12, 14),
        use_ai_assist=True,
    )
    summary = await draft_weekly_summary(mock_db, actor, body)

    assert len(captured_sql) == 3
    # Attendance, homework, and score queries all filter by date bounds
    assert "register_date >=" in captured_sql[0]
    assert "due_date >=" in captured_sql[1] and "due_date <=" in captured_sql[1]
    assert "exam_date >=" in captured_sql[2] and "exam_date <=" in captured_sql[2]
    assert "[Template-Assisted Draft" in summary.draft_narrative


@pytest.mark.anyio
async def test_bug07_existing_owner_email_returns_409_unless_reuse_opted_in() -> None:
    """BUG-07: create_platform_school rejects existing owner_email with 409 unless reuse_existing_user=True."""
    mock_db = AsyncMock()
    mock_db.begin = MagicMock()
    mock_db.begin.return_value.__aenter__ = AsyncMock(return_value=None)
    mock_db.begin.return_value.__aexit__ = AsyncMock(return_value=False)

    existing_plan = MagicMock(id=uuid.uuid4(), code="professional")
    existing_user = MagicMock(
        id=uuid.uuid4(), email="owner.a@example.test", is_platform_operator=False
    )
    # 1st scalar: existing_slug=None; 2nd: plan; 3rd: owner_user=existing_user
    mock_db.scalar = AsyncMock(side_effect=[None, existing_plan, existing_user])
    mock_db.add = MagicMock()
    mock_db.flush = AsyncMock()

    mock_request = MagicMock()
    mock_request.app.state.db_session_factory = MagicMock()
    mock_request.app.state.db_session_factory.return_value.__aenter__ = AsyncMock(return_value=mock_db)
    mock_request.app.state.db_session_factory.return_value.__aexit__ = AsyncMock(return_value=False)
    mock_request.app.state.settings = MagicMock()

    body = PlatformSchoolCreateRequest(
        slug="new-school-x",
        name="New School X",
        locale="en",
        plan_code="professional",
        subscription_status="trial",
        owner_email="owner.a@example.test",
        owner_name="Owner X",
        owner_password="StrongPassword123",
    )
    with pytest.raises(HTTPException) as exc:
        await create_platform_school(body, mock_request, operator=MagicMock(id=uuid.uuid4()))
    assert exc.value.status_code == 409
    assert "reuse_existing_user=true" in exc.value.detail
