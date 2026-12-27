"""Pupil leave: asking for it and deciding it."""

import uuid
from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.approvals.service import ask_approval
from app.modules.students.models import Student

from .models import StudentLeaveRequest


async def _audit(db: AsyncSession, actor: TenantContext, action: str, leave_id: uuid.UUID) -> None:
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=action,
        target_type="student_leave_request",
        target_id=str(leave_id),
    )


async def request_student_leave(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID, starts_on: date, ends_on: date, reason: str
) -> StudentLeaveRequest:
    # Locking the pupil makes a double click wait, so the second one finds the first.
    student = await db.scalar(
        select(Student.id).where(Student.school_id == actor.school_id, Student.id == student_id).with_for_update()
    )
    if student is None:
        raise HTTPException(404, "Student not found")
    same = await db.scalar(
        select(StudentLeaveRequest.id).where(
            StudentLeaveRequest.school_id == actor.school_id,
            StudentLeaveRequest.student_id == student_id,
            StudentLeaveRequest.starts_on == starts_on,
            StudentLeaveRequest.ends_on == ends_on,
            StudentLeaveRequest.status == "pending",
        ).limit(1)
    )  # fmt: skip
    if same is not None:
        raise HTTPException(409, "Leave for these dates is already waiting for approval")
    leave = StudentLeaveRequest(
        school_id=actor.school_id,
        student_id=student_id,
        starts_on=starts_on,
        ends_on=ends_on,
        reason=reason.strip(),
        status="pending",
    )
    db.add(leave)
    await db.flush()
    await _audit(db, actor, "student_leave.requested", leave.id)
    await ask_approval(db, actor, "leave", "student_leave_request", leave.id)
    return leave


async def decide_student_leave(
    db: AsyncSession, actor: TenantContext, leave_id: uuid.UUID, approved: bool
) -> StudentLeaveRequest:
    leave = await db.scalar(
        select(StudentLeaveRequest)
        .where(StudentLeaveRequest.school_id == actor.school_id, StudentLeaveRequest.id == leave_id)
        .with_for_update()
    )
    if leave is None:
        raise HTTPException(404, "Leave request not found")
    if leave.status != "pending":
        raise HTTPException(409, f"This leave is already {leave.status}")
    leave.status = "approved" if approved else "rejected"
    if approved:
        leave.approved_by_user_id = actor.user_id
        leave.approved_at = datetime.now(timezone.utc)
    await db.flush()
    await _audit(db, actor, f"student_leave.{leave.status}", leave.id)
    return leave
