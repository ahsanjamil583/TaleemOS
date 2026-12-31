"""Parent & Staff Portal Forms integration service.

Provides centralized eligibility, personalized assigned form status,
multi-child tracking, audience previews, pending recipients, and
in-app publication/reminder notices via the existing `send_notice` helper.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext
from app.modules.files.models import AuditEvent
from app.modules.forms import schemas as s
from app.modules.forms.models import CustomFormDefinition, CustomFormSubmission
from app.modules.forms.service import _LAYOUT_ONLY_TYPES, _targets, eligible
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.notifications.messages import ParentNotice, send_notice
from app.modules.setup.models import Section
from app.modules.staff.models import StaffProfile
from app.modules.students.models import Enrolment, Student, school_day
from app.modules.tenancy.models import Membership, Role, RoleGrant, User

CLOSING_SOON_WINDOW = timedelta(days=3)


def _count_questions(fields_json: list[dict[str, Any]] | None) -> int:
    return sum(
        1
        for f in (fields_json or [])
        if f.get("field_type", "short_text") not in _LAYOUT_ONLY_TYPES
    )


def _compute_window_status(form: CustomFormDefinition, now: datetime) -> str:
    if form.status == "archived" or not form.is_active:
        return "archived"
    if form.status == "closed":
        return "closed"
    if form.opens_at is not None and now < form.opens_at:
        return "scheduled"
    if form.closes_at is not None and now > form.closes_at:
        return "closed"
    if form.closes_at is not None and (form.closes_at - now) <= CLOSING_SOON_WINDOW:
        return "closing_soon"
    return "open"


async def list_my_assigned_forms(
    db: AsyncSession,
    actor: TenantContext,
    *,
    student_id: uuid.UUID | None = None,
    status_filter: str = "all",
) -> list[s.MyAssignedFormOut]:
    """Return eligible published/scheduled forms with personalized completion status.

    Automatically exposes existing published forms (e.g. School Transport Survey 2026-27 V2)
    without requiring any recreation, republication, or database migration.
    """
    now = datetime.now(timezone.utc)
    sid = actor.school_id

    # Always resolve currently authorized children for guardians so revoked children's
    # responses can NEVER leak even when student_id is omitted!
    authorized_student_ids: set[uuid.UUID] | None = None
    student_name: str | None = None
    section_name: str | None = None
    if actor.context_type == "guardian":
        day = school_day(sid)
        auth_rows = (
            await db.execute(
                select(Student.id, Student.full_name, Section.name)
                .select_from(StudentGuardianLink)
                .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
                .join(Student, Student.id == StudentGuardianLink.student_id)
                .outerjoin(
                    Enrolment,
                    (Enrolment.student_id == Student.id)
                    & (Enrolment.school_id == sid)
                    & (Enrolment.status == "active")
                    & (Enrolment.starts_on <= day)
                    & ((Enrolment.ends_on.is_(None)) | (Enrolment.ends_on >= day)),
                )
                .outerjoin(Section, Section.id == Enrolment.section_id)
                .where(
                    StudentGuardianLink.school_id == sid,
                    Guardian.school_id == sid,
                    Guardian.user_id == actor.user_id,
                    Student.school_id == sid,
                    Student.current_status == "active",
                    StudentGuardianLink.revoked_at.is_(None),
                    StudentGuardianLink.verified_at.is_not(None),
                    (StudentGuardianLink.expires_at.is_(None))
                    | (StudentGuardianLink.expires_at > now),
                )
            )
        ).all()
        authorized_student_ids = {r[0] for r in auth_rows}
        if student_id is not None:
            match = next((r for r in auth_rows if r[0] == student_id), None)
            if match is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not authorized to view forms for this student.",
                )
            student_name, section_name = match[1], match[2]

    forms = list(
        await db.scalars(
            select(CustomFormDefinition)
            .where(
                CustomFormDefinition.school_id == sid,
                CustomFormDefinition.is_active.is_(True),
                CustomFormDefinition.status.in_(("published", "scheduled", "closed")),
            )
            .order_by(
                CustomFormDefinition.closes_at.asc().nullslast(),
                CustomFormDefinition.published_at.desc().nullslast(),
                CustomFormDefinition.created_at.desc(),
            )
        )
    )

    if not forms:
        return []

    form_ids = [f.id for f in forms]
    # Fetch only the actor's own submissions for these forms
    my_subs = list(
        await db.scalars(
            select(CustomFormSubmission)
            .where(
                CustomFormSubmission.school_id == sid,
                CustomFormSubmission.form_definition_id.in_(form_ids),
                CustomFormSubmission.submitted_by_user_id == actor.user_id,
            )
            .order_by(CustomFormSubmission.submitted_at.desc())
        )
    )
    my_sub_by_key: dict[tuple[uuid.UUID, uuid.UUID | None], CustomFormSubmission] = {}
    my_any_sub_by_form: dict[uuid.UUID, CustomFormSubmission] = {}
    for sub in my_subs:
        # Never surface a submission belonging to a revoked/expired/inactive child
        if (
            authorized_student_ids is not None
            and sub.subject_id is not None
            and sub.subject_id not in authorized_student_ids
        ):
            continue
        k = (sub.form_definition_id, sub.subject_id)
        if k not in my_sub_by_key:
            my_sub_by_key[k] = sub
        if sub.form_definition_id not in my_any_sub_by_form:
            my_any_sub_by_form[sub.form_definition_id] = sub

    # For one_per_student privacy-safe check (whether ANY guardian already submitted for student_id)
    submitted_for_student_forms: set[uuid.UUID] = set()
    if student_id is not None:
        rows = await db.scalars(
            select(CustomFormSubmission.form_definition_id).where(
                CustomFormSubmission.school_id == sid,
                CustomFormSubmission.form_definition_id.in_(form_ids),
                CustomFormSubmission.subject_id == student_id,
            )
        )
        submitted_for_student_forms = set(rows.all())

    results: list[s.MyAssignedFormOut] = []
    for form in forms:
        # Check eligibility against the selected student (if guardian) or staff actor
        is_elig = await eligible(
            db,
            actor,
            form,
            subject_id=student_id if actor.context_type == "guardian" else None,
            listing=(actor.context_type == "guardian" and student_id is None),
        )
        if not is_elig:
            continue

        win_status = _compute_window_status(form, now)
        if win_status == "archived":
            continue

        # Determine actor's own matching submission
        if form.response_policy == "one_per_student" and student_id is not None:
            my_sub = my_sub_by_key.get((form.id, student_id))
            already_for_student = form.id in submitted_for_student_forms
        elif form.response_policy == "one_per_recipient":
            my_sub = my_any_sub_by_form.get(form.id)
            already_for_student = False
        else:
            # multiple
            my_sub = (
                my_sub_by_key.get((form.id, student_id))
                if student_id is not None
                else my_any_sub_by_form.get(form.id)
            )
            already_for_student = False

        is_submitted = my_sub is not None or (
            form.response_policy == "one_per_student" and already_for_student
        )
        if is_submitted:
            portal_status = "submitted"
        elif win_status == "scheduled":
            portal_status = "scheduled"
        elif win_status == "closed":
            portal_status = "closed"
        elif win_status == "closing_soon":
            portal_status = "closing_soon"
        else:
            portal_status = "pending"

        can_submit = False
        if win_status in ("open", "closing_soon"):
            if form.response_policy == "multiple":
                can_submit = True
            elif form.response_policy == "one_per_recipient":
                can_submit = my_sub is None
            elif form.response_policy == "one_per_student":
                can_submit = not already_for_student

        can_edit = bool(
            my_sub is not None
            and form.allow_edit_until_close
            and win_status in ("open", "closing_soon")
        )

        # Apply UI filter
        sf = (status_filter or "all").lower()
        if sf == "pending" and portal_status not in ("pending", "closing_soon"):
            continue
        if sf == "submitted" and portal_status != "submitted":
            continue
        if sf == "closed" and portal_status != "closed":
            continue

        my_sub_out = (
            s.FormSubmissionOut(
                id=my_sub.id,
                form_definition_id=my_sub.form_definition_id,
                form_version=my_sub.form_version,
                form_title=form.title,
                subject_id=my_sub.subject_id,
                campus_id=my_sub.campus_id,
                respondent_type=my_sub.respondent_type,
                status=my_sub.status,
                answers_json=my_sub.answers_json or {},
                submitted_at=my_sub.submitted_at,
                updated_at=my_sub.updated_at,
            )
            if my_sub is not None
            else None
        )

        results.append(
            s.MyAssignedFormOut(
                id=form.id,
                form_key=form.form_key,
                title=form.title,
                description=form.description,
                category=form.category,
                audience_type=form.audience_type,
                response_policy=form.response_policy,
                allow_edit_until_close=form.allow_edit_until_close,
                version=form.version,
                opens_at=form.opens_at,
                closes_at=form.closes_at,
                published_at=form.published_at,
                confirmation_message=form.confirmation_message,
                is_sensitive=form.is_sensitive,
                question_count=_count_questions(form.fields_json),
                fields_json=form.fields_json or [],
                portal_status=portal_status,
                can_submit=can_submit,
                can_edit=can_edit,
                already_submitted_for_student=(
                    already_for_student and my_sub is None
                ),
                student_id=student_id,
                student_name=student_name,
                section_name=section_name,
                my_submission=my_sub_out,
            )
        )

    return results


async def list_my_submissions(
    db: AsyncSession,
    actor: TenantContext,
    *,
    student_id: uuid.UUID | None = None,
) -> list[s.FormSubmissionOut]:
    authorized_student_ids: set[uuid.UUID] | None = None
    if actor.context_type == "guardian":
        now = datetime.now(timezone.utc)
        rows_auth = await db.scalars(
            select(Student.id)
            .select_from(StudentGuardianLink)
            .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
            .join(Student, Student.id == StudentGuardianLink.student_id)
            .where(
                StudentGuardianLink.school_id == actor.school_id,
                Guardian.school_id == actor.school_id,
                Guardian.user_id == actor.user_id,
                Student.school_id == actor.school_id,
                Student.current_status == "active",
                StudentGuardianLink.revoked_at.is_(None),
                StudentGuardianLink.verified_at.is_not(None),
                (StudentGuardianLink.expires_at.is_(None))
                | (StudentGuardianLink.expires_at > now),
            )
        )
        authorized_student_ids = set(rows_auth.all())
        if student_id is not None and student_id not in authorized_student_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are no longer authorized to view submissions for this student.",
            )

    stmt = (
        select(CustomFormSubmission, CustomFormDefinition.title)
        .join(
            CustomFormDefinition,
            CustomFormDefinition.id == CustomFormSubmission.form_definition_id,
        )
        .where(
            CustomFormSubmission.school_id == actor.school_id,
            CustomFormSubmission.submitted_by_user_id == actor.user_id,
        )
        .order_by(CustomFormSubmission.submitted_at.desc())
    )
    if student_id is not None:
        stmt = stmt.where(CustomFormSubmission.subject_id == student_id)
    rows = (await db.execute(stmt)).all()

    out: list[s.FormSubmissionOut] = []
    for sub, ftitle in rows:
        if (
            authorized_student_ids is not None
            and sub.subject_id is not None
            and sub.subject_id not in authorized_student_ids
        ):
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
                status=sub.status,
                answers_json=sub.answers_json or {},
                submitted_at=sub.submitted_at,
                updated_at=sub.updated_at,
            )
        )
    return out


async def resolve_eligible_recipients(
    db: AsyncSession,
    school_id: uuid.UUID,
    form: CustomFormDefinition,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (parent_recipients, staff_recipients) matching form audience rules."""
    try:
        filters = _targets(form.audience_config)
    except HTTPException:
        return [], []

    now = datetime.now(timezone.utc)
    day = school_day(school_id)
    parent_rows: list[dict[str, Any]] = []
    staff_rows: list[dict[str, Any]] = []

    if form.audience_type in ("parents", "both"):
        stmt = (
            select(
                Guardian.id,
                Guardian.user_id,
                Guardian.full_name,
                Student.id,
                Student.full_name,
                Section.name,
            )
            .select_from(StudentGuardianLink)
            .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
            .join(Student, Student.id == StudentGuardianLink.student_id)
            .outerjoin(
                Enrolment,
                (Enrolment.student_id == Student.id)
                & (Enrolment.school_id == school_id)
                & (Enrolment.status == "active")
                & (Enrolment.starts_on <= day)
                & ((Enrolment.ends_on.is_(None)) | (Enrolment.ends_on >= day)),
            )
            .outerjoin(Section, Section.id == Enrolment.section_id)
            .where(
                StudentGuardianLink.school_id == school_id,
                Guardian.school_id == school_id,
                Student.school_id == school_id,
                Student.current_status == "active",
                StudentGuardianLink.revoked_at.is_(None),
                StudentGuardianLink.verified_at.is_not(None),
                (StudentGuardianLink.expires_at.is_(None))
                | (StudentGuardianLink.expires_at > now),
            )
        )
        pfields = {
            "guardian_ids": Guardian.id,
            "student_ids": Student.id,
            "campus_ids": Section.campus_id,
            "class_ids": Section.class_level_id,
            "class_level_ids": Section.class_level_id,
            "section_ids": Section.id,
            "user_ids": Guardian.user_id,
        }
        for k, vals in filters.items():
            if k in pfields:
                stmt = stmt.where(pfields[k].in_(vals))
        seen_pairs: set[tuple[uuid.UUID, uuid.UUID]] = set()
        for gid, uid, gname, stid, sname, sec_name in (await db.execute(stmt)).all():
            if (gid, stid) in seen_pairs:
                continue
            seen_pairs.add((gid, stid))
            parent_rows.append(
                {
                    "guardian_id": gid,
                    "user_id": uid,
                    "guardian_name": gname,
                    "student_id": stid,
                    "student_name": sname,
                    "section_name": sec_name,
                }
            )

    if form.audience_type in ("staff", "both", "internal"):
        stmt = (
            select(Membership.id, Membership.user_id, User.full_name)
            .select_from(Membership)
            .join(User, User.id == Membership.user_id)
            .where(
                Membership.school_id == school_id,
                Membership.context_type == "staff",
                Membership.status == "active",
            )
        )
        staff_filter_keys = {"staff_ids", "role_ids", "role_codes", "campus_ids", "section_ids"}
        if any(k in filters for k in staff_filter_keys):
            stmt = (
                stmt.join(RoleGrant, RoleGrant.membership_id == Membership.id)
                .join(Role, Role.id == RoleGrant.role_id)
                .where(
                    RoleGrant.school_id == school_id,
                    Role.school_id == school_id,
                    RoleGrant.starts_on.is_(None) | (RoleGrant.starts_on <= day),
                    RoleGrant.ends_on.is_(None) | (RoleGrant.ends_on >= day),
                )
            )
            if "staff_ids" in filters:
                stmt = stmt.join(
                    StaffProfile, StaffProfile.membership_id == Membership.id
                ).where(StaffProfile.school_id == school_id, StaffProfile.status == "active")
            sfields = {
                "staff_ids": StaffProfile.id,
                "role_ids": Role.id,
                "role_codes": Role.code,
                "campus_ids": RoleGrant.campus_id,
                "section_ids": RoleGrant.section_id,
                "user_ids": Membership.user_id,
                "membership_ids": Membership.id,
            }
            for k, vals in filters.items():
                if k in sfields:
                    stmt = stmt.where(sfields[k].in_(vals))
        else:
            if "user_ids" in filters:
                stmt = stmt.where(Membership.user_id.in_(filters["user_ids"]))
            if "membership_ids" in filters:
                stmt = stmt.where(Membership.id.in_(filters["membership_ids"]))

        seen_mems: set[uuid.UUID] = set()
        for mid, uid, uname in (await db.execute(stmt)).all():
            if mid in seen_mems:
                continue
            seen_mems.add(mid)
            staff_rows.append({"membership_id": mid, "user_id": uid, "staff_name": uname})

    return parent_rows, staff_rows


async def get_audience_preview(
    db: AsyncSession,
    school_id: uuid.UUID,
    form: CustomFormDefinition,
) -> s.FormAudiencePreviewOut:
    parents, staff = await resolve_eligible_recipients(db, school_id, form)
    subs = list(
        await db.scalars(
            select(CustomFormSubmission).where(
                CustomFormSubmission.school_id == school_id,
                CustomFormSubmission.form_definition_id == form.id,
            )
        )
    )
    sub_users = {x.submitted_by_user_id for x in subs}
    sub_students = {x.subject_id for x in subs if x.subject_id is not None}

    eligible_students = {p["student_id"] for p in parents}
    eligible_guardians = {p["guardian_id"] for p in parents}

    if form.response_policy == "one_per_student" and form.audience_type == "parents":
        pending_count = sum(1 for sid in eligible_students if sid not in sub_students)
    else:
        pending_parents = sum(
            1
            for p in parents
            if p["user_id"] is not None and p["user_id"] not in sub_users
        )
        pending_staff = sum(1 for st in staff if st["user_id"] not in sub_users)
        pending_count = pending_parents + pending_staff

    return s.FormAudiencePreviewOut(
        form_id=form.id,
        eligible_students=len(eligible_students),
        eligible_guardians=len(eligible_guardians),
        eligible_staff=len(staff),
        submitted_count=len(subs),
        pending_count=pending_count,
    )


async def get_pending_recipients(
    db: AsyncSession,
    actor: TenantContext,
    form_id: uuid.UUID,
) -> list[s.FormPendingRecipientOut]:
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

    parents, staff = await resolve_eligible_recipients(db, actor.school_id, form)
    subs = list(
        await db.scalars(
            select(CustomFormSubmission).where(
                CustomFormSubmission.school_id == actor.school_id,
                CustomFormSubmission.form_definition_id == form.id,
            )
        )
    )
    sub_users = {x.submitted_by_user_id for x in subs}
    sub_students = {x.subject_id for x in subs if x.subject_id is not None}

    out: list[s.FormPendingRecipientOut] = []
    for p in parents:
        is_done = (
            p["student_id"] in sub_students
            if form.response_policy == "one_per_student"
            else (p["user_id"] in sub_users if p["user_id"] else False)
        )
        if not is_done:
            out.append(
                s.FormPendingRecipientOut(
                    recipient_type="guardian",
                    name=p["guardian_name"],
                    student_id=p["student_id"],
                    student_name=p["student_name"],
                    section_name=p["section_name"],
                )
            )
    for st in staff:
        if st["user_id"] not in sub_users:
            out.append(
                s.FormPendingRecipientOut(
                    recipient_type="staff",
                    name=st["staff_name"],
                )
            )
    return out


async def send_form_publication_notice(
    db: AsyncSession,
    school_id: uuid.UUID,
    form: CustomFormDefinition,
) -> int:
    """Send in-app publication notices once per form version via existing send_notice."""
    if form.status not in ("published", "scheduled") or not form.is_active:
        return 0
    already = await db.scalar(
        select(func.count(AuditEvent.id)).where(
            AuditEvent.school_id == school_id,
            AuditEvent.action == "form.publication_notified",
            AuditEvent.target_type == "custom_form",
            AuditEvent.target_id == str(form.id),
        )
    )
    if already and int(already) > 0:
        return 0

    parents, staff = await resolve_eligible_recipients(db, school_id, form)
    if not parents and not staff:
        return 0

    # Group by guardian_id so a multi-child parent receives one clean notice (satisfies uq_notification_deliveries_logical)
    by_guardian: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for p in parents:
        by_guardian.setdefault(p["guardian_id"], []).append(p)

    due_text = (
        f" before {form.closes_at.strftime('%d %b %Y')}"
        if form.closes_at is not None
        else ""
    )
    subject = f"New form available: {form.title}"
    parent_notices: list[ParentNotice] = []
    for gid, items in by_guardian.items():
        names = ", ".join(x["student_name"] for x in items)
        only_sid = items[0]["student_id"] if len(items) == 1 else None
        parent_notices.append(
            ParentNotice(
                guardian_id=gid,
                student_id=only_sid,
                body=f"New form available: {form.title}. Please complete the form for {names}{due_text}.",
            )
        )
    staff_ids = [st["membership_id"] for st in staff]
    staff_body = f"New form available: {form.title}. Please submit your response in My Forms{due_text}."

    deliver_at = form.opens_at if form.opens_at and form.opens_at > datetime.now(timezone.utc) else None
    await send_notice(
        db,
        school_id,
        ("custom_form", form.id),
        subject,
        parents=parent_notices,
        staff=staff_ids,
        staff_body=staff_body,
        at=deliver_at,
    )
    await record_audit_event(
        db,
        school_id=school_id,
        actor_user_id=None,
        actor_context="system",
        action="form.publication_notified",
        target_type="custom_form",
        target_id=str(form.id),
        metadata={"parents": len(parent_notices), "staff": len(staff_ids)},
    )
    return len(parent_notices) + len(staff_ids)


async def send_form_reminders(
    db: AsyncSession,
    actor: TenantContext,
    form_id: uuid.UUID,
) -> s.FormReminderResultOut:
    """Send in-app reminders strictly to eligible pending recipients."""
    form = await db.scalar(
        select(CustomFormDefinition).where(
            CustomFormDefinition.school_id == actor.school_id,
            CustomFormDefinition.id == form_id,
        )
    )
    if form is None:
        raise HTTPException(404, detail="Form not found")
    now = datetime.now(timezone.utc)
    if form.status != "published" or not form.is_active:
        raise HTTPException(409, detail="Reminders can only be sent for active published forms")
    if form.closes_at is not None and now > form.closes_at:
        raise HTTPException(409, detail="This form has already closed")

    parents, staff = await resolve_eligible_recipients(db, actor.school_id, form)
    subs = list(
        await db.scalars(
            select(CustomFormSubmission).where(
                CustomFormSubmission.school_id == actor.school_id,
                CustomFormSubmission.form_definition_id == form.id,
            )
        )
    )
    sub_users = {x.submitted_by_user_id for x in subs}
    sub_students = {x.subject_id for x in subs if x.subject_id is not None}

    due_text = (
        f" before {form.closes_at.strftime('%d %b %Y')}"
        if form.closes_at is not None
        else ""
    )
    by_guardian: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for p in parents:
        is_done = (
            p["student_id"] in sub_students
            if form.response_policy == "one_per_student"
            else (p["user_id"] in sub_users if p["user_id"] else False)
        )
        if not is_done:
            by_guardian.setdefault(p["guardian_id"], []).append(p)

    parent_notices: list[ParentNotice] = []
    for gid, items in by_guardian.items():
        names = ", ".join(x["student_name"] for x in items)
        only_sid = items[0]["student_id"] if len(items) == 1 else None
        parent_notices.append(
            ParentNotice(
                guardian_id=gid,
                student_id=only_sid,
                body=f"Reminder: Please complete '{form.title}' for {names}{due_text}.",
            )
        )
    staff_ids = [st["membership_id"] for st in staff if st["user_id"] not in sub_users]

    if parent_notices or staff_ids:
        await send_notice(
            db,
            actor.school_id,
            ("custom_form_reminder", form.id),
            f"Reminder: {form.title}",
            parents=parent_notices,
            staff=staff_ids,
            staff_body=f"Reminder: Please submit your response for '{form.title}' in My Forms{due_text}.",
        )
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="form.reminder_sent",
        target_type="custom_form",
        target_id=str(form.id),
        metadata={"parents_reminded": len(parent_notices), "staff_reminded": len(staff_ids)},
    )
    return s.FormReminderResultOut(
        form_id=form.id,
        parents_reminded=len(parent_notices),
        staff_reminded=len(staff_ids),
        total_reminded=len(parent_notices) + len(staff_ids),
    )
