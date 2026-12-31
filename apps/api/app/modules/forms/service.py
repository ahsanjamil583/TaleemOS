"""Custom Forms v2 service (Phases 1 & 2) with backward compatibility."""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.policy import has_permission
from app.core.tenancy import TenantContext
from app.modules.files.models import AuditEvent, StoredFile
from app.modules.forms import schemas as s
from app.modules.forms.models import (
    CustomFormDefinition,
    CustomFormSubmission,
    CustomFormSubmissionRevision,
)
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.setup.models import Section
from app.modules.staff.models import StaffProfile
from app.modules.students.models import Enrolment, Student, school_day
from app.modules.tenancy.models import Role, RoleGrant, User

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,20}$")
_LAYOUT_ONLY_TYPES = frozenset({"heading", "instructions"})


def _slugify_key(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", title.strip().lower()).strip("_")
    base = slug[:48] if slug else "custom_form"
    return f"{base}_{uuid.uuid4().hex[:6]}"


async def _enrich_form_out(
    db: AsyncSession,
    form: CustomFormDefinition,
    *,
    response_count: int | None = None,
    created_by_name: str | None = None,
) -> s.CustomFormOut:
    await db.refresh(form)
    if response_count is None:
        response_count = int(
            await db.scalar(
                select(func.count(CustomFormSubmission.id)).where(
                    CustomFormSubmission.school_id == form.school_id,
                    CustomFormSubmission.form_definition_id == form.id,
                )
            )
            or 0
        )
    if created_by_name is None:
        created_by_name = await db.scalar(
            select(User.full_name).where(User.id == form.created_by_user_id)
        )
    return s.CustomFormOut(
        id=form.id,
        form_key=form.form_key,
        title=form.title,
        description=form.description,
        category=form.category,
        status=form.status,
        audience_type=form.audience_type,
        audience_config=form.audience_config or {},
        response_policy=form.response_policy,
        allow_edit_until_close=form.allow_edit_until_close,
        opens_at=form.opens_at,
        closes_at=form.closes_at,
        confirmation_message=form.confirmation_message,
        is_sensitive=form.is_sensitive,
        version=form.version,
        edit_version=form.edit_version,
        change_summary=form.change_summary,
        fields_json=form.fields_json or [],
        is_active=form.is_active,
        response_count=response_count,
        created_by_name=created_by_name,
        published_at=form.published_at,
        created_at=form.created_at,
        updated_at=form.updated_at,
    )


def _validate_answers(fields: list[dict[str, Any]], answers: dict[str, Any]) -> None:
    allowed_keys = {
        f["key"] for f in fields if f.get("field_type") not in _LAYOUT_ONLY_TYPES
    }
    unknown = set(answers.keys()) - allowed_keys
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown form field(s): {', '.join(sorted(unknown))}",
        )

    for field in fields:
        ftype = field.get("field_type", "short_text")
        if ftype in _LAYOUT_ONLY_TYPES:
            continue
        key = field["key"]
        label = field.get("label") or key
        val = answers.get(key)
        is_empty = val is None or val == "" or val == []

        if field.get("required") and is_empty:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Missing required field '{label}'",
            )
        if is_empty:
            continue

        if ftype in ("text", "short_text", "long_text"):
            if not isinstance(val, str):
                raise HTTPException(422, detail=f"Field '{label}' must be text")
            if field.get("min_length") is not None and len(val) < int(field["min_length"]):
                raise HTTPException(422, detail=f"Field '{label}' is too short")
            if field.get("max_length") is not None and len(val) > int(field["max_length"]):
                raise HTTPException(422, detail=f"Field '{label}' exceeds maximum length")
        elif ftype == "email":
            if not isinstance(val, str) or not _EMAIL_RE.match(val.strip()):
                raise HTTPException(422, detail=f"Field '{label}' must be a valid email address")
        elif ftype == "phone":
            if not isinstance(val, str) or not _PHONE_RE.match(val.strip()):
                raise HTTPException(422, detail=f"Field '{label}' must be a valid phone number")
        elif ftype in ("number", "rating"):
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise HTTPException(422, detail=f"Field '{label}' must be a number")
            if ftype == "rating" and not (1 <= float(val) <= 5):
                raise HTTPException(422, detail=f"Field '{label}' must be between 1 and 5")
            if field.get("min_value") is not None and float(val) < float(field["min_value"]):
                raise HTTPException(422, detail=f"Field '{label}' is below minimum value")
            if field.get("max_value") is not None and float(val) > float(field["max_value"]):
                raise HTTPException(422, detail=f"Field '{label}' exceeds maximum value")
        elif ftype == "boolean":
            if not isinstance(val, bool):
                raise HTTPException(422, detail=f"Field '{label}' must be yes or no")
        elif ftype in ("select", "radio"):
            opts = field.get("options") or []
            if opts and str(val) not in opts:
                raise HTTPException(422, detail=f"Invalid option selected for '{label}'")
        elif ftype == "checkbox":
            if not isinstance(val, list):
                raise HTTPException(422, detail=f"Field '{label}' must be a list of choices")
            opts = set(field.get("options") or [])
            if opts and any(str(v) not in opts for v in val):
                raise HTTPException(422, detail=f"Invalid choice selected for '{label}'")
            if field.get("min_select") is not None and len(val) < int(field["min_select"]):
                raise HTTPException(422, detail=f"Select at least {field['min_select']} option(s) for '{label}'")
            if field.get("max_select") is not None and len(val) > int(field["max_select"]):
                raise HTTPException(422, detail=f"Select at most {field['max_select']} option(s) for '{label}'")


async def create_form_version(
    db: AsyncSession, actor: TenantContext, body: s.CustomFormCreate
) -> CustomFormDefinition:
    sid = actor.school_id
    _targets(body.audience_config)
    form_key = (body.form_key or "").strip().lower() or _slugify_key(body.title)

    # Validate field keys unique
    seen_keys: set[str] = set()
    for f in body.fields:
        if f.key in seen_keys:
            raise HTTPException(422, detail=f"Duplicate question identifier '{f.key}'")
        seen_keys.add(f.key)

    target_status = body.status
    if target_status == "published" and not body.fields:
        raise HTTPException(422, detail="Add at least one question before publishing a form")

    max_ver = await db.scalar(
        select(func.coalesce(func.max(CustomFormDefinition.version), 0)).where(
            CustomFormDefinition.school_id == sid,
            CustomFormDefinition.form_key == form_key,
        )
    )
    now = datetime.now(timezone.utc)
    if target_status == "published":
        active = list(
            await db.scalars(
                select(CustomFormDefinition).where(
                    CustomFormDefinition.school_id == sid,
                    CustomFormDefinition.form_key == form_key,
                    CustomFormDefinition.is_active.is_(True),
                    CustomFormDefinition.status == "published",
                )
            )
        )
        for row in active:
            row.is_active = False
            row.status = "archived"

    form = CustomFormDefinition(
        school_id=sid,
        form_key=form_key,
        title=body.title.strip(),
        description=body.description.strip() if body.description else None,
        category=body.category,
        status=target_status,
        audience_type=body.audience_type,
        audience_config=body.audience_config or {},
        response_policy=body.response_policy,
        allow_edit_until_close=body.allow_edit_until_close,
        opens_at=body.opens_at,
        closes_at=body.closes_at,
        confirmation_message=body.confirmation_message,
        is_sensitive=body.is_sensitive,
        version=(max_ver or 0) + 1,
        edit_version=1,
        change_summary=body.change_summary,
        fields_json=[f.model_dump() for f in body.fields],
        is_active=(target_status != "archived"),
        created_by_user_id=actor.user_id,
        published_at=now if target_status == "published" else None,
    )
    db.add(form)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="form.created",
        target_type="custom_form",
        target_id=str(form.id),
        metadata={"form_key": form.form_key, "version": form.version, "status": form.status},
    )
    return form


async def update_draft_form(
    db: AsyncSession, actor: TenantContext, form_id: uuid.UUID, body: s.CustomFormDraftUpdate
) -> CustomFormDefinition:
    form = await db.scalar(
        select(CustomFormDefinition)
        .where(CustomFormDefinition.school_id == actor.school_id, CustomFormDefinition.id == form_id)
        .with_for_update()
    )
    if form is None:
        raise HTTPException(404, detail="Form not found")
    if form.status != "draft":
        raise HTTPException(
            409,
            detail="Only draft forms can be edited in place. Duplicate or create a new version to revise a published form.",
        )
    if body.expected_edit_version is not None and form.edit_version != body.expected_edit_version:
        raise HTTPException(409, detail="This draft was modified by another user. Please refresh.")

    if body.title is not None:
        form.title = body.title.strip()
    if body.description is not None:
        form.description = body.description.strip() or None
    if body.category is not None:
        form.category = body.category
    if body.audience_type is not None:
        form.audience_type = body.audience_type
    if body.audience_config is not None:
        _targets(body.audience_config)
        form.audience_config = body.audience_config
    if body.response_policy is not None:
        form.response_policy = body.response_policy
    if body.allow_edit_until_close is not None:
        form.allow_edit_until_close = body.allow_edit_until_close
    if body.opens_at is not None:
        form.opens_at = body.opens_at
    if body.closes_at is not None:
        form.closes_at = body.closes_at
    if body.confirmation_message is not None:
        form.confirmation_message = body.confirmation_message
    if body.is_sensitive is not None:
        form.is_sensitive = body.is_sensitive
    if body.change_summary is not None:
        form.change_summary = body.change_summary
    if body.fields is not None:
        seen: set[str] = set()
        for f in body.fields:
            if f.key in seen:
                raise HTTPException(422, detail=f"Duplicate question identifier '{f.key}'")
            seen.add(f.key)
        form.fields_json = [f.model_dump() for f in body.fields]

    form.edit_version = (form.edit_version or 1) + 1
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="form.draft_updated",
        target_type="custom_form",
        target_id=str(form.id),
    )
    return form


async def set_form_status(
    db: AsyncSession,
    actor: TenantContext,
    form_id: uuid.UUID,
    action: str,
    body: s.FormPublishRequest | None = None,
) -> CustomFormDefinition:
    form = await db.scalar(
        select(CustomFormDefinition)
        .where(CustomFormDefinition.school_id == actor.school_id, CustomFormDefinition.id == form_id)
        .with_for_update()
    )
    if form is None:
        raise HTTPException(404, detail="Form not found")
    now = datetime.now(timezone.utc)

    if action == "publish":
        if not form.fields_json:
            raise HTTPException(422, detail="Add at least one question before publishing")
        # Archive previous published versions of the same form_key
        prev = list(
            await db.scalars(
                select(CustomFormDefinition).where(
                    CustomFormDefinition.school_id == actor.school_id,
                    CustomFormDefinition.form_key == form.form_key,
                    CustomFormDefinition.id != form.id,
                    CustomFormDefinition.status == "published",
                )
            )
        )
        for p in prev:
            p.status = "archived"
            p.is_active = False
        if body and body.opens_at is not None:
            form.opens_at = body.opens_at
        if body and body.closes_at is not None:
            form.closes_at = body.closes_at
        if body and body.change_summary is not None:
            form.change_summary = body.change_summary
        form.status = "scheduled" if (form.opens_at and form.opens_at > now) else "published"
        form.is_active = True
        form.published_at = now
    elif action == "close":
        if form.status not in ("published", "scheduled"):
            raise HTTPException(409, detail=f"Cannot close a form in status '{form.status}'")
        form.status = "closed"
        form.is_active = False
    elif action == "reopen":
        if form.status != "closed":
            raise HTTPException(409, detail="Only closed forms can be reopened")
        form.status = "published"
        form.is_active = True
    elif action == "archive":
        form.status = "archived"
        form.is_active = False
    else:
        raise HTTPException(422, detail=f"Unknown form action: {action}")

    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"form.{action}",
        target_type="custom_form",
        target_id=str(form.id),
        metadata={"status": form.status},
    )
    return form


async def duplicate_form(
    db: AsyncSession, actor: TenantContext, form_id: uuid.UUID
) -> CustomFormDefinition:
    orig = await db.scalar(
        select(CustomFormDefinition).where(
            CustomFormDefinition.school_id == actor.school_id,
            CustomFormDefinition.id == form_id,
        )
    )
    if orig is None:
        raise HTTPException(404, detail="Form not found")
    dup = CustomFormDefinition(
        school_id=actor.school_id,
        form_key=_slugify_key(orig.title),
        title=f"{orig.title} (Copy)"[:160],
        description=orig.description,
        category=orig.category,
        status="draft",
        audience_type=orig.audience_type,
        audience_config=dict(orig.audience_config or {}),
        response_policy=orig.response_policy,
        allow_edit_until_close=orig.allow_edit_until_close,
        confirmation_message=orig.confirmation_message,
        is_sensitive=orig.is_sensitive,
        version=1,
        edit_version=1,
        fields_json=[dict(f) for f in (orig.fields_json or [])],
        is_active=True,
        created_by_user_id=actor.user_id,
    )
    db.add(dup)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="form.duplicated",
        target_type="custom_form",
        target_id=str(dup.id),
        metadata={"source_form_id": str(orig.id)},
    )
    return dup


async def delete_unused_form(
    db: AsyncSession, actor: TenantContext, form_id: uuid.UUID
) -> None:
    form = await db.scalar(
        select(CustomFormDefinition)
        .where(CustomFormDefinition.school_id == actor.school_id, CustomFormDefinition.id == form_id)
        .with_for_update()
    )
    if form is None:
        raise HTTPException(404, detail="Form not found")
    sub_count = int(
        await db.scalar(
            select(func.count(CustomFormSubmission.id)).where(
                CustomFormSubmission.school_id == actor.school_id,
                CustomFormSubmission.form_definition_id == form.id,
            )
        )
        or 0
    )
    if sub_count > 0 or form.published_at is not None:
        raise HTTPException(
            409,
            detail="This form has responses or publication history and cannot be permanently deleted. Archive it instead.",
        )
    await db.delete(form)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="form.deleted",
        target_type="custom_form",
        target_id=str(form_id),
    )


async def list_forms(
    db: AsyncSession,
    school_id: uuid.UUID,
    *,
    status_filter: str | None = None,
    category: str | None = None,
    audience: str | None = None,
    q: str | None = None,
) -> list[s.CustomFormOut]:
    stmt = (
        select(CustomFormDefinition, User.full_name)
        .outerjoin(User, User.id == CustomFormDefinition.created_by_user_id)
        .where(CustomFormDefinition.school_id == school_id)
    )
    if status_filter and status_filter != "all":
        stmt = stmt.where(CustomFormDefinition.status == status_filter)
    if category and category != "all":
        stmt = stmt.where(CustomFormDefinition.category == category)
    if audience and audience != "all":
        stmt = stmt.where(CustomFormDefinition.audience_type == audience)
    if q and q.strip():
        needle = f"%{q.strip().lower()}%"
        stmt = stmt.where(func.lower(CustomFormDefinition.title).like(needle))
    stmt = stmt.order_by(CustomFormDefinition.updated_at.desc(), CustomFormDefinition.version.desc())
    rows = (await db.execute(stmt)).all()

    counts_rows = (
        await db.execute(
            select(CustomFormSubmission.form_definition_id, func.count(CustomFormSubmission.id))
            .where(CustomFormSubmission.school_id == school_id)
            .group_by(CustomFormSubmission.form_definition_id)
        )
    ).all()
    counts = {fid: int(c) for fid, c in counts_rows}

    return [
        await _enrich_form_out(db, f, response_count=counts.get(f.id, 0), created_by_name=name)
        for f, name in rows
    ]


async def get_forms_dashboard_summary(db: AsyncSession, school_id: uuid.UUID) -> s.FormDashboardSummary:
    status_rows = (
        await db.execute(
            select(CustomFormDefinition.status, func.count(CustomFormDefinition.id))
            .where(CustomFormDefinition.school_id == school_id)
            .group_by(CustomFormDefinition.status)
        )
    ).all()
    by_status = {st: int(c) for st, c in status_rows}
    total_resp = int(
        await db.scalar(
            select(func.count(CustomFormSubmission.id)).where(
                CustomFormSubmission.school_id == school_id
            )
        )
        or 0
    )
    return s.FormDashboardSummary(
        total_forms=sum(by_status.values()),
        draft_forms=by_status.get("draft", 0),
        published_forms=by_status.get("published", 0) + by_status.get("scheduled", 0),
        closed_forms=by_status.get("closed", 0),
        archived_forms=by_status.get("archived", 0),
        total_responses=total_resp,
    )


_TARGETS = {
    "campus_ids", "class_ids", "class_level_ids", "section_ids", "student_ids",
    "guardian_ids", "staff_ids", "membership_ids", "user_ids", "role_codes", "role_ids",
}


def _targets(config):
    result = {}
    for key, values in (config or {}).items():
        if key not in _TARGETS or not isinstance(values, list) or not values:
            raise HTTPException(422, "Select at least one recipient for each supported audience filter.")
        try:
            result[key] = [str(v) if key == "role_codes" else uuid.UUID(str(v)) for v in values]
        except ValueError:
            raise HTTPException(422, "Invalid form audience selection.") from None
    return result


async def eligible(db, actor, form, subject_id=None, *, listing=False):
    """Intersect all configured restrictions. Never trust a submitted campus as proof of eligibility."""
    try:
        filters = _targets(form.audience_config)
    except HTTPException:
        return False
    for key, value in (("user_ids", actor.user_id), ("membership_ids", actor.membership_id)):
        if key in filters and value not in filters.pop(key):
            return False
    sid = actor.school_id
    if actor.context_type == "guardian":
        if form.audience_type not in ("parents", "both"):
            return False
        now = datetime.now(timezone.utc)
        stmt = (select(Student.id).select_from(StudentGuardianLink)
                .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
                .join(Student, Student.id == StudentGuardianLink.student_id)
                .where(StudentGuardianLink.school_id == sid, Guardian.school_id == sid,
                       Guardian.user_id == actor.user_id, Student.school_id == sid,
                       Student.current_status == "active", StudentGuardianLink.revoked_at.is_(None),
                       StudentGuardianLink.verified_at.is_not(None),
                       (StudentGuardianLink.expires_at.is_(None)) | (StudentGuardianLink.expires_at > now)))
        if subject_id is not None:
            stmt = stmt.where(Student.id == subject_id)
        elif not listing and filters.keys() - {"guardian_ids"}:
            return False
        if filters.keys() & {"campus_ids", "class_ids", "class_level_ids", "section_ids"}:
            day = school_day(sid)
            stmt = (stmt.join(Enrolment, Enrolment.student_id == Student.id)
                    .join(Section, Section.id == Enrolment.section_id)
                    .where(Enrolment.school_id == sid, Section.school_id == sid,
                           Enrolment.status == "active", Enrolment.starts_on <= day,
                           Enrolment.ends_on.is_(None) | (Enrolment.ends_on >= day)))
        fields = {"guardian_ids": Guardian.id, "student_ids": Student.id, "campus_ids": Section.campus_id,
                  "class_ids": Section.class_level_id, "class_level_ids": Section.class_level_id,
                  "section_ids": Section.id}
    else:
        if form.audience_type == "parents" and (form.audience_config or not (
            await has_permission(db, actor, "forms.manage") or await has_permission(db, actor, "setup.manage")
        )):
            return False
        if not filters:
            return True
        day = school_day(sid)
        stmt = (select(RoleGrant.id).join(Role, Role.id == RoleGrant.role_id)
                .where(RoleGrant.school_id == sid, Role.school_id == sid,
                       RoleGrant.membership_id == actor.membership_id,
                       RoleGrant.starts_on.is_(None) | (RoleGrant.starts_on <= day),
                       RoleGrant.ends_on.is_(None) | (RoleGrant.ends_on >= day)))
        if "staff_ids" in filters:
            stmt = stmt.join(StaffProfile, StaffProfile.membership_id == RoleGrant.membership_id).where(
                StaffProfile.school_id == sid, StaffProfile.status == "active")
        fields = {"staff_ids": StaffProfile.id, "role_ids": Role.id, "role_codes": Role.code,
                  "campus_ids": RoleGrant.campus_id, "section_ids": RoleGrant.section_id}
    for key, values in filters.items():
        if key not in fields:
            return False
        stmt = stmt.where(fields[key].in_(values))
    return await db.scalar(stmt.limit(1)) is not None


async def _validate_file_attachments(
    db: AsyncSession,
    actor: TenantContext,
    form: CustomFormDefinition,
    fields: list[dict[str, Any]],
    answers: dict[str, Any],
    *,
    subject_id: uuid.UUID | None = None,
    existing_answers: dict[str, Any] | None = None,
) -> None:
    """Ensure every submitted file answer references an approved form attachment bound to this user, form, and student."""
    for field in fields:
        if field.get("field_type") != "file":
            continue
        key = field["key"]
        val = answers.get(key)
        if val is None or val == "":
            continue
        if existing_answers and existing_answers.get(key) == val:
            continue
        if not isinstance(val, str) or not val.startswith("stored-file:"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Invalid attachment reference for '{field.get('label') or key}'. Please upload the file first.",
            )
        parts = val.split(":", 2)
        if len(parts) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Malformed attachment reference for '{field.get('label') or key}'.",
            )
        try:
            file_id = uuid.UUID(parts[1])
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Invalid attachment ID for '{field.get('label') or key}'.",
            ) from None
        rec = await db.scalar(
            select(StoredFile).where(
                StoredFile.school_id == actor.school_id,
                StoredFile.id == file_id,
            )
        )
        if (
            rec is None
            or rec.source_module != "forms"
            or rec.category != "form_attachments"
            or rec.scan_status != "approved"
            or rec.cleanup_status != "active"
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Referenced attachment was not found or is not approved.",
            )
        if rec.uploaded_by_user_id != actor.user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot submit an attachment uploaded by another user.",
            )
        # Bind strictly to the original form and student recorded at upload time
        upload_ev = await db.scalar(
            select(AuditEvent).where(
                AuditEvent.school_id == actor.school_id,
                AuditEvent.action == "form.attachment_uploaded",
                AuditEvent.target_type == "stored_file",
                AuditEvent.target_id == str(file_id),
            )
        )
        if upload_ev is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Attachment binding record could not be verified.",
            )
        meta = upload_ev.metadata_json or {}
        if meta.get("form_id") != str(form.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This attachment was uploaded for a different form and cannot be reused here.",
            )
        bound_student = meta.get("student_id")
        if bound_student is not None and bound_student != (str(subject_id) if subject_id else None):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This attachment was uploaded for a different student and cannot be reused.",
            )


async def submit_form(
    db: AsyncSession,
    actor: TenantContext,
    form_id: uuid.UUID,
    body: s.FormSubmitRequest,
    *,
    idempotency_key: str | None = None,
) -> CustomFormSubmission:
    form = await db.scalar(
        select(CustomFormDefinition).where(
            CustomFormDefinition.school_id == actor.school_id, CustomFormDefinition.id == form_id
        )
    )
    if form is None:
        raise HTTPException(status_code=404, detail="Form definition not found")

    if not await eligible(db, actor, form, body.subject_id):
        raise HTTPException(403, "This form is not assigned to you or the selected student.")
    if idempotency_key is not None and (not idempotency_key.strip() or len(idempotency_key) > 128):
        raise HTTPException(422, "Idempotency-Key must contain 1 to 128 characters.")
    clean_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
    req_hash = compute_request_hash(
        {
            "form_id": str(form_id),
            "subject_id": str(body.subject_id) if body.subject_id else None,
            "answers": body.answers,
        }
    )
    if clean_key:
        prior = await check_idempotency_receipt(
            db,
            school_id=actor.school_id,
            actor_user_id=actor.user_id,
            operation=f"submitForm:{form_id}",
            idempotency_key=clean_key,
            request_hash=req_hash,
        )
        if prior is not None:
            existing_id = uuid.UUID(str(prior.response_body["id"]))
            existing_sub = await db.get(CustomFormSubmission, existing_id)
            if existing_sub is not None:
                return existing_sub

    now = datetime.now(timezone.utc)
    if form.status == "archived" or not form.is_active:
        raise HTTPException(status_code=409, detail="This form has been archived and no longer accepts responses")
    if form.status == "closed":
        raise HTTPException(status_code=409, detail="This form is closed and no longer accepts responses")
    if form.status == "draft":
        raise HTTPException(status_code=409, detail="Draft forms cannot accept submissions")
    if form.opens_at is not None and now < form.opens_at:
        raise HTTPException(status_code=409, detail="This form is not open for submissions yet")
    if form.closes_at is not None and now > form.closes_at:
        raise HTTPException(status_code=409, detail="This form's closing date has passed")

    if body.expected_version is not None and form.version != body.expected_version:
        raise HTTPException(
            status_code=409,
            detail="This form has been updated to a newer version. Please refresh and review the latest questions before submitting.",
        )

    if form.response_policy == "one_per_student" and body.subject_id is None:
        raise HTTPException(422, "Please select a student for this form.")
    # Serialize concurrent submissions for the same policy scope using a transaction advisory lock
    if form.response_policy == "one_per_student" and body.subject_id is not None:
        await db.execute(
            select(
                func.pg_advisory_xact_lock(
                    func.hashtextextended(
                        f"form_sub_student:{actor.school_id}:{form.id}:{body.subject_id}", 0
                    )
                )
            )
        )
    elif form.response_policy == "one_per_recipient":
        await db.execute(
            select(
                func.pg_advisory_xact_lock(
                    func.hashtextextended(
                        f"form_sub_user:{actor.school_id}:{form.id}:{actor.user_id}", 0
                    )
                )
            )
        )
    # Enforce submission policy
    if form.response_policy == "one_per_recipient":
        dup = await db.scalar(
            select(CustomFormSubmission.id).where(
                CustomFormSubmission.school_id == actor.school_id,
                CustomFormSubmission.form_definition_id == form.id,
                CustomFormSubmission.submitted_by_user_id == actor.user_id,
            )
        )
        if dup is not None:
            raise HTTPException(409, detail="You have already submitted a response to this form")
    elif form.response_policy == "one_per_student" and body.subject_id is not None:
        dup = await db.scalar(
            select(CustomFormSubmission.id).where(
                CustomFormSubmission.school_id == actor.school_id,
                CustomFormSubmission.form_definition_id == form.id,
                CustomFormSubmission.subject_id == body.subject_id,
            )
        )
        if dup is not None:
            raise HTTPException(409, detail="A response has already been submitted for this student")

    _validate_answers(form.fields_json or [], body.answers)
    await _validate_file_attachments(
        db, actor, form, form.fields_json or [], body.answers, subject_id=body.subject_id
    )

    scoped_idem = (
        hashlib.sha256(f"{actor.user_id}:{form.id}:{clean_key}".encode("utf-8")).hexdigest()
        if clean_key
        else None
    )
    sub = CustomFormSubmission(
        school_id=actor.school_id,
        form_definition_id=form.id,
        form_version=form.version,
        subject_id=body.subject_id,
        campus_id=body.campus_id,
        respondent_type="guardian" if actor.context_type == "guardian" else "staff",
        status="submitted",
        answers_json=body.answers,
        idempotency_key=scoped_idem,
        submitted_by_user_id=actor.user_id,
    )
    db.add(sub)
    await db.flush()
    if clean_key:
        await store_idempotency_receipt(
            db,
            school_id=actor.school_id,
            actor_user_id=actor.user_id,
            operation=f"submitForm:{form_id}",
            idempotency_key=clean_key,
            request_hash=req_hash,
            response_status=200,
            response_body={"id": str(sub.id)},
        )
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="form.submitted",
        target_type="custom_form_submission",
        target_id=str(sub.id),
        metadata={"form_id": str(form.id), "version": form.version},
    )
    return sub


async def edit_submission(
    db: AsyncSession,
    actor: TenantContext,
    submission_id: uuid.UUID,
    body: s.FormSubmissionEditRequest,
) -> CustomFormSubmission:
    sub = await db.scalar(
        select(CustomFormSubmission)
        .where(
            CustomFormSubmission.school_id == actor.school_id,
            CustomFormSubmission.id == submission_id,
        )
        .with_for_update()
    )
    if sub is None:
        raise HTTPException(404, detail="Submission not found")
    if sub.submitted_by_user_id != actor.user_id and not await has_permission(db, actor, "setup.manage"):
        raise HTTPException(403, detail="You can only edit your own submission")
    form = await db.get(CustomFormDefinition, sub.form_definition_id)
    assert form is not None
    if not form.allow_edit_until_close and not await has_permission(db, actor, "setup.manage"):
        raise HTTPException(403, detail="Editing is disabled for this form")
    now = datetime.now(timezone.utc)
    if form.status == "archived" or not form.is_active:
        raise HTTPException(409, detail="Archived forms cannot be edited")
    if form.status == "closed":
        raise HTTPException(409, detail="Closed forms cannot be edited")
    if form.opens_at is not None and now < form.opens_at:
        raise HTTPException(409, detail="This form is not open for edits yet")
    if form.closes_at is not None and now > form.closes_at:
        raise HTTPException(409, detail="This form is closed for edits")
    if not await eligible(db, actor, form, sub.subject_id):
        raise HTTPException(403, "You are no longer eligible to edit this response.")

    _validate_answers(form.fields_json or [], body.answers)
    await _validate_file_attachments(
        db,
        actor,
        form,
        form.fields_json or [],
        body.answers,
        subject_id=sub.subject_id,
        existing_answers=dict(sub.answers_json or {}),
    )

    rev_count = int(
        await db.scalar(
            select(func.count(CustomFormSubmissionRevision.id)).where(
                CustomFormSubmissionRevision.school_id == actor.school_id,
                CustomFormSubmissionRevision.submission_id == sub.id,
            )
        )
        or 0
    )
    db.add(
        CustomFormSubmissionRevision(
            school_id=actor.school_id,
            submission_id=sub.id,
            revision_number=rev_count + 1,
            answers_json=dict(sub.answers_json or {}),
            edited_by_user_id=actor.user_id,
            edit_reason=body.edit_reason,
        )
    )
    sub.answers_json = body.answers
    sub.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="form.submission_revised",
        target_type="custom_form_submission",
        target_id=str(sub.id),
    )
    return sub


async def list_submissions(
    db: AsyncSession,
    school_id: uuid.UUID,
    *,
    actor: TenantContext | None = None,
    form_id: uuid.UUID | None = None,
    form_key: str | None = None,
) -> list[s.FormSubmissionOut]:
    stmt = (
        select(CustomFormSubmission, CustomFormDefinition.title, CustomFormDefinition.is_sensitive, User.full_name)
        .join(CustomFormDefinition, CustomFormDefinition.id == CustomFormSubmission.form_definition_id)
        .outerjoin(User, User.id == CustomFormSubmission.submitted_by_user_id)
        .where(CustomFormSubmission.school_id == school_id)
    )
    if form_id is not None:
        stmt = stmt.where(CustomFormSubmission.form_definition_id == form_id)
    elif form_key:
        stmt = stmt.where(CustomFormDefinition.form_key == form_key)
    rows = (await db.execute(stmt.order_by(CustomFormSubmission.submitted_at.desc()))).all()

    can_sensitive = True
    if actor is not None:
        can_sensitive = await has_permission(db, actor, "forms.sensitive.read") or await has_permission(
            db, actor, "setup.manage"
        )

    out: list[s.FormSubmissionOut] = []
    for sub, ftitle, is_sens, rname in rows:
        if is_sens and not can_sensitive and actor is not None and sub.submitted_by_user_id != actor.user_id:
            continue
        out.append(
            s.FormSubmissionOut(
                id=sub.id,
                form_definition_id=sub.form_definition_id,
                form_version=sub.form_version,
                form_title=ftitle,
                subject_id=sub.subject_id,
                campus_id=sub.campus_id,
                respondent_type=sub.respondent_type,
                respondent_name=rname,
                status=sub.status,
                answers_json=sub.answers_json or {},
                submitted_at=sub.submitted_at,
                updated_at=sub.updated_at,
            )
        )
    return out


async def get_form_analytics(
    db: AsyncSession, actor: TenantContext, form_id: uuid.UUID
) -> s.FormAnalyticsOut:
    form = await db.scalar(
        select(CustomFormDefinition).where(
            CustomFormDefinition.school_id == actor.school_id,
            CustomFormDefinition.id == form_id,
        )
    )
    if form is None:
        raise HTTPException(404, detail="Form not found")
    if form.is_sensitive and not (
        await has_permission(db, actor, "forms.sensitive.read")
        or await has_permission(db, actor, "setup.manage")
    ):
        raise HTTPException(403, detail="Sensitive form permission required")

    subs = list(
        await db.scalars(
            select(CustomFormSubmission).where(
                CustomFormSubmission.school_id == actor.school_id,
                CustomFormSubmission.form_definition_id == form.id,
            )
        )
    )
    stats: list[dict[str, Any]] = []
    for f in form.fields_json or []:
        ftype = f.get("field_type", "short_text")
        if ftype in _LAYOUT_ONLY_TYPES:
            continue
        key = f["key"]
        vals = [sub.answers_json.get(key) for sub in subs if key in (sub.answers_json or {}) and sub.answers_json.get(key) not in (None, "", [])]
        entry: dict[str, Any] = {
            "key": key,
            "label": f.get("label") or key,
            "field_type": ftype,
            "answered_count": len(vals),
        }
        if ftype in ("boolean", "select", "radio"):
            counts: dict[str, int] = {}
            for v in vals:
                lbl = ("Yes" if v else "No") if ftype == "boolean" else str(v)
                counts[lbl] = counts.get(lbl, 0) + 1
            entry["distribution"] = [
                {"option": k, "count": c, "percent": round((c / len(vals)) * 100, 1) if vals else 0.0}
                for k, c in counts.items()
            ]
        elif ftype == "checkbox":
            counts = {}
            for lst in vals:
                if isinstance(lst, list):
                    for item in lst:
                        counts[str(item)] = counts.get(str(item), 0) + 1
            entry["distribution"] = [
                {"option": k, "count": c, "percent": round((c / len(vals)) * 100, 1) if vals else 0.0}
                for k, c in counts.items()
            ]
        elif ftype in ("number", "rating"):
            nums = [float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
            if nums:
                entry["average"] = round(sum(nums) / len(nums), 2)
                entry["total"] = round(sum(nums), 2)
        stats.append(entry)

    return s.FormAnalyticsOut(
        form_id=form.id,
        form_title=form.title,
        total_responses=len(subs),
        field_stats=stats,
    )
