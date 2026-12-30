from __future__ import annotations

import hashlib
import json
import logging
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import record_audit_event
from app.core.policy import can_write, has_permission, writable
from app.core.tenancy import TenantContext, set_transaction_school_context
from app.modules.attendance.models import AttendanceMark, AttendanceRegister, StudentLeaveRequest
from app.modules.attendance.reporting import load_school_days
from app.modules.exams.models import ExamAssessment, ExamSession, GradingScale, ResultSnapshot
from app.modules.homework.models import HomeworkCompletion, HomeworkTask
from app.modules.planning import schemas as s
from app.modules.planning.models import EarlySupportFlag
from app.modules.planning.service import leadership_campuses
from app.modules.setup.models import ClassLevel, SchoolSetting, Section, Subject
from app.modules.setup.schemas import GradingPolicyValue
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.tenancy.models import Role, RoleGrant, RolePermission, School, User
from app.modules.students.models import Enrolment, Student, school_day

THRESHOLDS_KEY = "early_support_thresholds"
DEFAULT_THRESHOLDS = {
    "repeated_absences_days": 3,
    "falling_scores_drop_pct": 20,
    "unfinished_work_count": 3,
}
logger = logging.getLogger("taleemos.support_flags")


def _evidence_sig(source_type: str, evidence: dict) -> str:
    payload = json.dumps({"source_type": source_type, "evidence": evidence}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _open_flag_conflict(exc: IntegrityError) -> bool:
    return (
        getattr(exc.orig, "sqlstate", None) == "23505"
        and getattr(getattr(exc.orig, "diag", None), "constraint_name", None) == "uq_esf_open_student_source"
    )


async def get_thresholds(db: AsyncSession, school_id: uuid.UUID) -> s.SupportFlagThresholdsOut:
    row = await db.scalar(
        select(SchoolSetting).where(
            SchoolSetting.school_id == school_id, SchoolSetting.key == THRESHOLDS_KEY
        )
    )
    raw = row.value if row and isinstance(row.value, dict) else {}
    return s.SupportFlagThresholdsOut(**{**DEFAULT_THRESHOLDS, **raw}, version=row.version if row else 0)


async def update_thresholds(
    db: AsyncSession, actor: TenantContext, body: s.SupportFlagThresholdsUpdate
) -> s.SupportFlagThresholdsOut:
    await writable(db, actor.school_id)
    val = body.model_dump()
    row = await db.scalar(
        select(SchoolSetting)
        .where(SchoolSetting.school_id == actor.school_id, SchoolSetting.key == THRESHOLDS_KEY)
        .with_for_update()
    )
    if row is None:
        row = SchoolSetting(school_id=actor.school_id, key=THRESHOLDS_KEY, value=val, version=1)
        db.add(row)
    else:
        val = {**row.value, **body.model_dump(exclude_unset=True)}
        row.value = val
        row.version += 1
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="planning.support_thresholds.updated",
        target_type="school_setting",
        target_id=THRESHOLDS_KEY,
        metadata={**val, "version": row.version},
    )
    return s.SupportFlagThresholdsOut(**val, version=row.version)


async def _fetch_active_students_meta(
    db: AsyncSession,
    school_id: uuid.UUID,
    *,
    allowed_campuses: set[uuid.UUID] | None = None,
    allowed_sections: set[uuid.UUID] | None = None,
) -> dict[uuid.UUID, dict]:
    stmt = (
        select(
            Student.id,
            Student.full_name,
            Student.admission_no,
            ClassLevel.name,
            Section.name,
            Section.id,
            Section.campus_id,
            Enrolment.starts_on,
            Enrolment.ends_on,
        )
        .join(
            Enrolment,
            and_(
                Enrolment.school_id == Student.school_id,
                Enrolment.student_id == Student.id,
                Enrolment.status == "active",
            ),
        )
        .join(
            Section,
            and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id),
        )
        .join(
            ClassLevel,
            and_(ClassLevel.school_id == Section.school_id, ClassLevel.id == Section.class_level_id),
        )
        .where(Student.school_id == school_id, Student.status == "active")
    )
    if allowed_campuses is not None:
        stmt = stmt.where(Section.campus_id.in_(allowed_campuses))
    if allowed_sections is not None:
        stmt = stmt.where(Section.id.in_(allowed_sections))

    rows = (await db.execute(stmt)).all()
    return {
        stu_id: {
            "student_name": full_name,
            "admission_no": admission_no,
            "class_name": cls_name,
            "section_name": sec_name,
            "section_id": str(sec_id),
            "campus_id": str(campus_id),
            "enrolment_starts_on": enr_start,
            "enrolment_ends_on": enr_end,
        }
        for stu_id, full_name, admission_no, cls_name, sec_name, sec_id, campus_id, enr_start, enr_end in rows
    }


async def _accessible_students(
    db: AsyncSession, actor: TenantContext
) -> dict[uuid.UUID, dict]:
    """Return active students visible to `actor` mapped to display and enrolment metadata."""
    sid = actor.school_id
    today = date.today()

    # School-wide management authority (owners / school-wide student managers).
    school_wide = await has_permission(
        db, actor, "setup.manage", require_school_wide=True
    ) or await has_permission(db, actor, "students.manage", require_school_wide=True)

    allowed_campuses: set[uuid.UUID] | None = None
    allowed_sections: set[uuid.UUID] | None = None

    if not school_wide:
        grant_rows = (
            await db.execute(
                select(RoleGrant.campus_id, RoleGrant.section_id, RolePermission.permission_key)
                .join(Role, Role.id == RoleGrant.role_id)
                .join(RolePermission, RolePermission.role_id == Role.id)
                .where(
                    RoleGrant.school_id == sid,
                    RoleGrant.membership_id == actor.membership_id,
                    Role.school_id == sid,
                    RolePermission.school_id == sid,
                    RolePermission.permission_key.in_(
                        ["setup.manage", "students.manage", "students.read", "attendance.submit"]
                    ),
                    or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= today),
                    or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= today),
                )
            )
        ).all()

        campus_wide_ids = {
            c
            for c, sec, p in grant_rows
            if sec is None and c is not None and p in ("setup.manage", "students.manage")
        }
        if campus_wide_ids:
            allowed_campuses = campus_wide_ids
        else:
            # Teachers & section-scoped staff: only explicit section grants and active teaching assignments.
            sec_ids = {sec for _, sec, _ in grant_rows if sec is not None}
            ta_secs = set(
                await db.scalars(
                    select(TeachingAssignment.section_id)
                    .join(
                        StaffProfile,
                        and_(
                            StaffProfile.school_id == TeachingAssignment.school_id,
                            StaffProfile.id == TeachingAssignment.staff_profile_id,
                        ),
                    )
                    .where(
                        TeachingAssignment.school_id == sid,
                        StaffProfile.membership_id == actor.membership_id,
                        or_(TeachingAssignment.starts_on.is_(None), TeachingAssignment.starts_on <= today),
                        or_(TeachingAssignment.ends_on.is_(None), TeachingAssignment.ends_on >= today),
                    )
                )
            )
            allowed_sections = sec_ids | ta_secs
            if not allowed_sections:
                return {}

    return await _fetch_active_students_meta(
        db, sid, allowed_campuses=allowed_campuses, allowed_sections=allowed_sections
    )


async def _user_names(db: AsyncSession, user_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not user_ids:
        return {}
    rows = (
        await db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))
    ).all()
    return {uid: name for uid, name in rows}


def _flag_to_out(
    row: EarlySupportFlag,
    student_meta: dict | None,
    names: dict[uuid.UUID, str],
    can_dismiss: bool,
) -> s.EarlySupportFlagOut:
    meta = student_meta or {}
    raised_by = (
        "System Generated"
        if row.origin == "system"
        else names.get(row.created_by_user_id, "Staff") if row.created_by_user_id else "Staff"
    )
    decided_by = names.get(row.decided_by_user_id) if row.decided_by_user_id else None
    return s.EarlySupportFlagOut(
        can_dismiss=can_dismiss and row.status in ("open", "reviewed"),
        id=row.id,
        school_id=row.school_id,
        student_id=row.student_id,
        student_name=meta.get("student_name", "Student"),
        admission_no=meta.get("admission_no", ""),
        class_name=meta.get("class_name", ""),
        section_name=meta.get("section_name", ""),
        source_type=row.source_type,
        origin=row.origin,
        raised_by_name=raised_by,
        reason=row.reason,
        evidence_json=row.evidence_json or {},
        status=row.status,
        decision_note=row.decision_note,
        decided_by_name=decided_by,
        decided_at=row.decided_at,
        history_json=list(row.history_json or []),
        created_at=row.created_at,
    )


async def _student_meta_for_ids(
    db: AsyncSession, school_id: uuid.UUID, student_ids: set[uuid.UUID]
) -> dict[uuid.UUID, dict[str, str]]:
    if not student_ids:
        return {}
    rows = (
        await db.execute(
            select(
                Student.id,
                Student.full_name,
                Student.admission_no,
                ClassLevel.name,
                Section.name,
            )
            .outerjoin(
                Enrolment,
                and_(
                    Enrolment.school_id == Student.school_id,
                    Enrolment.student_id == Student.id,
                    Enrolment.status == "active",
                ),
            )
            .outerjoin(
                Section,
                and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id),
            )
            .outerjoin(
                ClassLevel,
                and_(ClassLevel.school_id == Section.school_id, ClassLevel.id == Section.class_level_id),
            )
            .where(Student.school_id == school_id, Student.id.in_(student_ids))
        )
    ).all()
    return {
        stu_id: {
            "student_name": full_name,
            "admission_no": admission_no or "",
            "class_name": cls_name or "",
            "section_name": sec_name or "",
        }
        for stu_id, full_name, admission_no, cls_name, sec_name in rows
    }


async def list_accessible_students(
    db: AsyncSession, actor: TenantContext
) -> list[s.SupportFlagStudentOptionOut]:
    meta = await _accessible_students(db, actor)
    return sorted(
        [
            s.SupportFlagStudentOptionOut(
                student_id=stu_id,
                student_name=info["student_name"],
                admission_no=info["admission_no"],
                class_name=info["class_name"],
                section_id=uuid.UUID(info["section_id"]),
                section_name=info["section_name"],
            )
            for stu_id, info in meta.items()
        ],
        key=lambda x: (x.class_name, x.section_name, x.student_name),
    )


async def create_early_support_flag(
    db: AsyncSession, actor: TenantContext, body: s.EarlySupportFlagCreate
) -> s.EarlySupportFlagOut:
    await writable(db, actor.school_id)
    await db.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtextextended(f"esf_flag:{actor.school_id}:{body.student_id}:{body.source_type}", 0)
            )
        )
    )
    accessible = await _accessible_students(db, actor)
    if body.student_id not in accessible:
        exists = await db.scalar(
            select(Student.id).where(Student.school_id == actor.school_id, Student.id == body.student_id)
        )
        if exists is None:
            raise HTTPException(status_code=404, detail="Student not found")
        raise HTTPException(status_code=403, detail="You are not authorized to flag this student")

    existing_open = await db.scalar(
        select(EarlySupportFlag.id).where(
            EarlySupportFlag.school_id == actor.school_id,
            EarlySupportFlag.student_id == body.student_id,
            EarlySupportFlag.source_type == body.source_type,
            EarlySupportFlag.status == "open",
        )
    )
    if existing_open is not None:
        raise HTTPException(
            status_code=409,
            detail="An open support flag of this type already exists for this student",
        )

    evidence = dict(body.evidence_json or {})
    if body.evidence_note and body.evidence_note.strip():
        evidence["note"] = body.evidence_note.strip()
    sig = _evidence_sig(body.source_type, evidence)

    row = EarlySupportFlag(
        school_id=actor.school_id,
        student_id=body.student_id,
        source_type=body.source_type,
        origin="manual",
        reason=body.reason.strip(),
        evidence_json=evidence,
        evidence_signature=sig,
        status="open",
        created_by_user_id=actor.user_id,
        history_json=[],
    )
    try:
        async with db.begin_nested():
            db.add(row)
            await db.flush()
    except IntegrityError as exc:
        if not _open_flag_conflict(exc):
            raise
        raise HTTPException(
            status_code=409,
            detail="An open support flag of this type already exists for this student",
        ) from exc
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="planning.support_flag.created",
        target_type="early_support_flag",
        target_id=str(row.id),
        metadata={"source_type": body.source_type, "origin": "manual"},
    )
    names = await _user_names(db, {actor.user_id})
    meta = accessible[body.student_id]
    return _flag_to_out(row, meta, names, uuid.UUID(meta["campus_id"]) in await leadership_campuses(db, actor))


async def decide_early_support_flag(
    db: AsyncSession, actor: TenantContext, flag_id: uuid.UUID, body: s.EarlySupportDecisionRequest
) -> s.EarlySupportFlagOut:
    await writable(db, actor.school_id)
    row = await db.scalar(
        select(EarlySupportFlag)
        .where(EarlySupportFlag.school_id == actor.school_id, EarlySupportFlag.id == flag_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Support flag not found")

    accessible = await _accessible_students(db, actor)
    if row.student_id not in accessible:
        raise HTTPException(status_code=403, detail="You are not authorized to review this support flag")

    can_dismiss = uuid.UUID(accessible[row.student_id]["campus_id"]) in await leadership_campuses(db, actor)
    if body.status == "dismissed" and not can_dismiss:
        raise HTTPException(403, "Only a principal or owner for this campus can dismiss a support flag")

    if row.status in ("family_contacted", "dismissed"):
        raise HTTPException(status_code=409, detail=f"Support flag is already {row.status}")
    if row.status == "reviewed" and body.status == "reviewed":
        raise HTTPException(status_code=409, detail="Support flag is already marked as reviewed")

    now = datetime.now(UTC)
    note = body.decision_note.strip()
    names = await _user_names(
        db, {actor.user_id} | ({row.created_by_user_id} if row.created_by_user_id else set())
    )
    history = list(row.history_json or [])
    history.append(
        {
            "status": body.status,
            "decision_note": note,
            "actor_user_id": str(actor.user_id),
            "actor_name": names.get(actor.user_id, "Staff"),
            "decided_at": now.isoformat(),
        }
    )

    row.status = body.status
    row.decision_note = note
    row.decided_by_user_id = actor.user_id
    row.decided_at = now
    row.history_json = history
    await db.flush()

    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="planning.support_flag.decided",
        target_type="early_support_flag",
        target_id=str(row.id),
        metadata={"status": body.status, "decision_note": note},
    )
    return _flag_to_out(row, accessible[row.student_id], names, can_dismiss)


async def list_early_support_flags(
    db: AsyncSession, actor: TenantContext, *, status_filter: str | None = None
) -> list[s.EarlySupportFlagOut]:
    accessible = await _accessible_students(db, actor)
    if not accessible:
        return []
    stmt = (
        select(EarlySupportFlag)
        .where(
            EarlySupportFlag.school_id == actor.school_id,
            EarlySupportFlag.student_id.in_(accessible.keys()),
        )
        .order_by(EarlySupportFlag.created_at.desc())
    )
    if status_filter and status_filter != "all":
        stmt = stmt.where(EarlySupportFlag.status == status_filter)
    rows = list(await db.scalars(stmt))
    if not rows:
        return []

    user_ids: set[uuid.UUID] = set()
    for r in rows:
        if r.created_by_user_id:
            user_ids.add(r.created_by_user_id)
        if r.decided_by_user_id:
            user_ids.add(r.decided_by_user_id)
    names = await _user_names(db, user_ids)
    meta = await _student_meta_for_ids(db, actor.school_id, {r.student_id for r in rows})
    campuses = await leadership_campuses(db, actor)
    return [
        _flag_to_out(r, meta.get(r.student_id) or accessible[r.student_id], names,
                     uuid.UUID(accessible[r.student_id]["campus_id"]) in campuses)
        for r in rows
    ]


async def _detect_repeated_absences(
    db: AsyncSession,
    sid: uuid.UUID,
    students_meta: dict[uuid.UUID, dict],
    school_today: date,
    threshold_days: int,
) -> list[tuple[uuid.UUID, str, str, dict]]:
    student_ids = set(students_meta.keys())
    section_ids = {uuid.UUID(m["section_id"]) for m in students_meta.values()}
    sections = {
        sec.id: sec
        for sec in await db.scalars(
            select(Section).where(Section.school_id == sid, Section.id.in_(section_ids))
        )
    }
    school_days = await load_school_days(db, sid)

    approved_leaves = list(
        await db.scalars(
            select(StudentLeaveRequest).where(
                StudentLeaveRequest.school_id == sid,
                StudentLeaveRequest.student_id.in_(student_ids),
                StudentLeaveRequest.status == "approved",
            )
        )
    )
    leave_dates_by_student: dict[uuid.UUID, set[date]] = defaultdict(set)
    for lr in approved_leaves:
        d = lr.starts_on
        while d <= lr.ends_on:
            leave_dates_by_student[lr.student_id].add(d)
            d = date.fromordinal(d.toordinal() + 1)

    lookback_start = date.fromordinal(school_today.toordinal() - max(45, threshold_days * 5))
    att_rows = (
        await db.execute(
            select(AttendanceMark.student_id, AttendanceRegister.register_date, AttendanceMark.status)
            .join(
                AttendanceRegister,
                and_(
                    AttendanceRegister.school_id == AttendanceMark.school_id,
                    AttendanceRegister.id == AttendanceMark.register_id,
                ),
            )
            .where(
                AttendanceMark.school_id == sid,
                AttendanceMark.student_id.in_(student_ids),
                AttendanceRegister.state.in_(("confirmed", "corrected")),
                AttendanceRegister.register_date >= lookback_start,
                AttendanceRegister.register_date <= school_today,
            )
        )
    ).all()

    # Aggregate multiple periods on the same day: 'P'/'L'/'H' overrides 'A'.
    day_status_by_student: dict[uuid.UUID, dict[date, str]] = defaultdict(dict)
    for stu_id, reg_date, st in att_rows:
        day_map = day_status_by_student[stu_id]
        if reg_date not in day_map or st in ("P", "L", "H"):
            day_map[reg_date] = st

    candidates: list[tuple[uuid.UUID, str, str, dict]] = []
    for stu_id, meta in students_meta.items():
        sec = sections.get(uuid.UUID(meta["section_id"]))
        if sec is None:
            continue
        day_map = day_status_by_student.get(stu_id)
        if not day_map:
            continue
        enr_start: date | None = meta.get("enrolment_starts_on")
        enr_end: date | None = meta.get("enrolment_ends_on")
        leaves = leave_dates_by_student[stu_id]

        streak_dates: list[str] = []
        cursor = min(school_today, enr_end) if enr_end else school_today
        lower = max(lookback_start, enr_start) if enr_start else lookback_start
        while cursor >= lower:
            if not school_days.is_school_day(sec, cursor) or cursor in leaves:
                cursor = date.fromordinal(cursor.toordinal() - 1)
                continue
            status = day_map.get(cursor)
            if status is None:
                # Today's register may not be taken yet; missing historical scheduled days break the streak.
                if cursor == school_today and not streak_dates:
                    cursor = date.fromordinal(cursor.toordinal() - 1)
                    continue
                break
            if status == "A":
                streak_dates.append(str(cursor))
                cursor = date.fromordinal(cursor.toordinal() - 1)
                continue
            break

        if len(streak_dates) >= threshold_days:
            streak_sorted = sorted(streak_dates)
            candidates.append(
                (
                    stu_id,
                    "repeated_absences",
                    f"Absent for {len(streak_sorted)} consecutive scheduled school days",
                    {"consecutive_days": len(streak_sorted), "dates": streak_sorted},
                )
            )
    return candidates


def _report_concerns(payload, grade, pct, session_id, name, bands, configured_pass, rules, assess_meta, section):
    """Return None outside this section, or the latest report's overall and weighted subject concerns."""
    fail_labels = {"f", "fail", "failed"}
    fail_limit = next((
        float(band["max_percent"]) for band in bands
        if str(band.get("label", "")).strip().lower() in fail_labels and "max_percent" in band
    ), None)
    policy = configured_pass or {}
    cutoff = float(policy.get("pass_percentage", fail_limit if fail_limit is not None
                              else GradingPolicyValue().pass_percentage))
    subjects = defaultdict(list)
    in_section = False
    components = (payload or {}).get("components", [])
    if not isinstance(components, list):
        return None
    for comp in components:
        if not isinstance(comp, dict):
            continue
        try:
            paper, subject = assess_meta[uuid.UUID(str(comp.get("assessment_id")))]
        except (ValueError, KeyError):
            continue
        if str(paper.section_id) != section or paper.exam_session_id != session_id:
            continue
        in_section = True
        if comp.get("status") != "scored":
            continue
        try:
            maximum = float(comp["max_marks"])
            obtained = float(comp["obtained"])
            weight = float(comp.get("weight_percent", paper.weight_percent))
        except (ValueError, TypeError, KeyError):
            continue
        if maximum <= 0 or weight <= 0:
            continue
        passing = float(paper.pass_marks) * 100 / maximum if paper.pass_marks else cutoff
        subjects[paper.subject_id].append((subject, weight, obtained * 100 / maximum, passing))
    if not in_section:
        return None
    failed = []
    if rules.flag_failed_subjects:
        for rows in subjects.values():
            total_weight = sum(row[1] for row in rows)
            score = round(sum(w * mark for _, w, mark, _ in rows) / total_weight, 2)
            minimum = round(sum(w * limit for _, w, _, limit in rows) / total_weight, 2)
            if score < minimum:
                failed.append({"subject": rows[0][0], "percentage": score, "pass_percentage": minimum})
    failed_result = rules.flag_failed_result and (
        grade.strip().lower() in fail_labels or (fail_limit is None and float(pct) < cutoff)
    )
    if not failed_result and not failed:
        return {}
    return {
        "exam_id": str(session_id), "exam": name, "percentage": pct, "grade": grade,
        "failed_result": failed_result, "failed_subjects": sorted(failed, key=lambda row: row["subject"]),
    }


async def _detect_falling_scores(
    db: AsyncSession,
    sid: uuid.UUID,
    students_meta: dict[uuid.UUID, dict],
    school_today: date,
    rules: s.SupportFlagThresholdsOut,
) -> list[tuple[uuid.UUID, str, str, dict]]:
    student_ids = set(students_meta.keys())

    # Only immutable components from published ResultSnapshots qualify (never draft/approved-only or raw ScoreEntry).
    latest = (
        select(
            ResultSnapshot.student_id,
            ResultSnapshot.exam_session_id,
            func.max(ResultSnapshot.snapshot_version).label("version"),
        )
        .where(
            ResultSnapshot.school_id == sid,
            ResultSnapshot.student_id.in_(student_ids),
            ResultSnapshot.status == "published",
        )
        .group_by(ResultSnapshot.student_id, ResultSnapshot.exam_session_id)
        .subquery()
    )
    pub_snaps = (
        await db.execute(
            select(
                ResultSnapshot.student_id, ResultSnapshot.payload_json, ResultSnapshot.grade_label,
                ResultSnapshot.percentage_text, ExamSession.id, ExamSession.name, GradingScale.bands_json,
            )
            .select_from(ResultSnapshot)
            .join(ExamSession, and_(ExamSession.school_id == sid, ExamSession.id == ResultSnapshot.exam_session_id))
            .join(GradingScale, and_(GradingScale.school_id == sid, GradingScale.id == ExamSession.grading_scale_id))
            .join(latest, and_(
                ResultSnapshot.student_id == latest.c.student_id,
                ResultSnapshot.exam_session_id == latest.c.exam_session_id,
                ResultSnapshot.snapshot_version == latest.c.version,
            ))
            .where(ResultSnapshot.school_id == sid)
            .order_by(func.coalesce(ResultSnapshot.published_at, ResultSnapshot.created_at).desc(),
                      ResultSnapshot.created_at.desc(), ResultSnapshot.id.desc())
        )
    ).all()
    if not pub_snaps:
        return []

    # Select the version before filtering components. A correction can remove or exempt a paper.
    scores: dict[tuple[uuid.UUID, uuid.UUID], float] = {}
    assessment_ids = set()
    for student_id, payload, *_ in pub_snaps:
        components = (payload or {}).get("components", [])
        if not isinstance(components, list):
            continue
        for comp in components:
            if not isinstance(comp, dict):
                continue
            try:
                aid = uuid.UUID(str(comp.get("assessment_id")))
                assessment_ids.add(aid)
                if comp.get("status") != "scored":
                    continue
                obtained = float(comp.get("obtained"))
                maximum = float(comp.get("max_marks"))
            except (ValueError, TypeError):
                continue
            if maximum > 0:
                scores[student_id, aid] = round(obtained / maximum * 100, 2)
    if not assessment_ids:
        return []

    assess_rows = (
        await db.execute(
            select(ExamAssessment, Subject.name)
            .join(
                Subject,
                and_(Subject.school_id == ExamAssessment.school_id, Subject.id == ExamAssessment.subject_id),
            )
            .where(
                ExamAssessment.school_id == sid,
                ExamAssessment.id.in_(assessment_ids),
            )
        )
    ).all()
    assess_meta = {a.id: (a, sub_name) for a, sub_name in assess_rows}

    configured_pass = await db.scalar(select(SchoolSetting.value).where(
        SchoolSetting.school_id == sid, SchoolSetting.key == "grading_policy",
    ))
    academic: dict[uuid.UUID, dict] = {}
    seen = set()
    for student, payload, grade, pct, session_id, name, bands in pub_snaps:
        if student in seen:
            continue
        report = _report_concerns(
            payload, grade, pct, session_id, name, bands, configured_pass, rules,
            assess_meta, students_meta[student]["section_id"],
        )
        if report is not None:
            seen.add(student)
            if report:
                academic[student] = report

    scores_by_comparable: dict[tuple[uuid.UUID, uuid.UUID, str], list[tuple[ExamAssessment, str, float]]] = defaultdict(list)
    for (stu_id, aid), pct in scores.items():
        if aid not in assess_meta:
            continue
        assessment, sub_name = assess_meta[aid]
        if assessment.exam_date > school_today or str(assessment.section_id) != students_meta[stu_id]["section_id"]:
            continue
        scores_by_comparable[(stu_id, assessment.subject_id, assessment.assessment_type)].append(
            (assessment, sub_name, pct)
        )

    declines: dict[uuid.UUID, list[dict]] = defaultdict(list)
    for (stu_id, _, a_type), series in scores_by_comparable.items():
        if len(series) < 2:
            continue
        series.sort(key=lambda item: (item[0].exam_date, item[0].created_at, str(item[0].id)))
        recent = series[-rules.low_score_count:]
        if (rules.flag_consistently_low and len(recent) == rules.low_score_count
                and all(score < rules.low_score_pct for _, _, score in recent)):
            academic.setdefault(stu_id, {}).setdefault("low_scores", []).append({
                "subject": recent[-1][1], "assessment_type": a_type, "limit": rules.low_score_pct,
                "scores": [score for _, _, score in recent],
                "assessment_ids": [str(paper.id) for paper, _, _ in recent],
            })
        prev_a, prev_sub, prev_pct = series[-2]
        curr_a, _, curr_pct = series[-1]
        drop = round(prev_pct - curr_pct, 2)
        if drop >= rules.falling_scores_drop_pct:
            declines[stu_id].append({
                "subject": prev_sub,
                "assessment_type": a_type,
                "previous_assessment_id": str(prev_a.id),
                "previous_assessment": prev_a.title,
                "previous_pct": prev_pct,
                "current_assessment_id": str(curr_a.id),
                "current_assessment": curr_a.title,
                "current_pct": curr_pct,
                "drop_pct": drop,
            })

    candidates = []
    for student_id in sorted(declines.keys() | academic.keys()):
        items = declines[student_id]
        items.sort(key=lambda item: (item["subject"], item["assessment_type"], item["current_assessment_id"]))
        reason = "Falling scores in " + ", ".join(dict.fromkeys(item["subject"] for item in items))
        # Preserve existing signatures for single declines, including previously dismissed flags.
        evidence = items[0] if len(items) == 1 else {"declines": items}
        if student_id in academic:
            details = academic[student_id]
            if "low_scores" in details:
                details["low_scores"].sort(key=lambda row: row["assessment_ids"])
            evidence = {"declines": items, "academic": details}
            reasons = []
            if details.get("failed_result"):
                reasons.append(f"{details['exam']} \u2014 {details['percentage']}% (Grade {details['grade']})")
            if details.get("failed_subjects"):
                reasons.append("Below passing marks in " + ", ".join(r["subject"] for r in details["failed_subjects"]))
            if details.get("low_scores"):
                reasons.append("Consistently low scores")
            if items:
                reasons.append(reason)
            reason = ". ".join(reasons)
        candidates.append((student_id, "falling_scores", reason, evidence))
    return candidates


async def _detect_unfinished_work(
    db: AsyncSession,
    sid: uuid.UUID,
    students_meta: dict[uuid.UUID, dict],
    school_today: date,
    hw_threshold: int,
) -> list[tuple[uuid.UUID, str, str, dict]]:
    student_ids = set(students_meta.keys())
    hw_rows = (
        await db.execute(
            select(
                HomeworkCompletion.student_id,
                HomeworkTask.id,
                HomeworkTask.section_id,
                HomeworkTask.title,
                HomeworkTask.due_date,
            )
            .join(
                HomeworkTask,
                and_(
                    HomeworkTask.school_id == HomeworkCompletion.school_id,
                    HomeworkTask.id == HomeworkCompletion.homework_id,
                ),
            )
            .where(
                HomeworkCompletion.school_id == sid,
                HomeworkCompletion.student_id.in_(student_ids),
                HomeworkTask.status == "published",
                HomeworkTask.due_date < school_today,
                HomeworkCompletion.completion_status == "incomplete",
            )
            .order_by(HomeworkTask.due_date.desc())
        )
    ).all()

    hw_by_student: dict[uuid.UUID, list[tuple[str, str, str]]] = defaultdict(list)
    for stu_id, hw_id, sec_id, title, due in hw_rows:
        if str(sec_id) != students_meta[stu_id]["section_id"]:
            continue
        hw_by_student[stu_id].append((str(hw_id), title, str(due)))

    candidates: list[tuple[uuid.UUID, str, str, dict]] = []
    for stu_id, items in hw_by_student.items():
        if len(items) >= hw_threshold:
            candidates.append(
                (
                    stu_id,
                    "unfinished_work",
                    f"{len(items)} overdue incomplete homework assignments",
                    {
                        "count": len(items),
                        "assignments": [
                            {"homework_id": hid, "title": t, "due_date": d} for hid, t, d in items
                        ],
                    },
                )
            )
    return candidates


async def _scan_school_students(
    db: AsyncSession,
    sid: uuid.UUID,
    students_meta: dict[uuid.UUID, dict],
    *,
    actor_user_id: uuid.UUID | None,
    actor_context: str,
) -> s.SupportFlagScanOut:
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"esf_scan:{sid}", 0)))
    )
    if not students_meta:
        return s.SupportFlagScanOut(created_count=0, skipped_duplicates=0)

    student_ids = set(students_meta.keys())
    thresholds = await get_thresholds(db, sid)
    school_today = await db.scalar(select(school_day(sid)))

    existing_rows = list(
        await db.scalars(
            select(EarlySupportFlag)
            .where(
                EarlySupportFlag.school_id == sid,
                EarlySupportFlag.student_id.in_(student_ids),
            )
            .order_by(EarlySupportFlag.created_at.desc())
        )
    )
    open_flags = {(r.student_id, r.source_type): r for r in existing_rows if r.status == "open"}
    latest_sig: dict[tuple[uuid.UUID, str], str] = {}
    for r in existing_rows:
        key = (r.student_id, r.source_type)
        if key not in latest_sig and r.evidence_signature:
            latest_sig[key] = r.evidence_signature

    candidates: list[tuple[uuid.UUID, str, str, dict]] = []
    candidates.extend(
        await _detect_repeated_absences(
            db, sid, students_meta, school_today, thresholds.repeated_absences_days
        )
    )
    candidates.extend(
        await _detect_falling_scores(
            db, sid, students_meta, school_today, thresholds
        )
    )
    candidates.extend(
        await _detect_unfinished_work(
            db, sid, students_meta, school_today, thresholds.unfinished_work_count
        )
    )

    created = 0
    skipped = 0
    for stu_id, source_type, reason, evidence in candidates:
        key = (stu_id, source_type)
        sig = _evidence_sig(source_type, evidence)
        if key in open_flags or latest_sig.get(key) == sig:
            skipped += 1
            continue
        row = EarlySupportFlag(
            school_id=sid,
            student_id=stu_id,
            source_type=source_type,
            origin="system",
            reason=reason[:300],
            evidence_json=evidence,
            evidence_signature=sig,
            status="open",
            created_by_user_id=None,
            history_json=[],
        )
        try:
            async with db.begin_nested():
                db.add(row)
                await db.flush()
            latest_sig[key] = sig
            created += 1
        except IntegrityError as exc:
            if not _open_flag_conflict(exc):
                raise
            # A concurrent manual entry won the insert. Attach the current comparison on this scan.
            if source_type == "falling_scores":
                winner = await db.scalar(select(EarlySupportFlag).where(
                    EarlySupportFlag.school_id == sid,
                    EarlySupportFlag.student_id == stu_id,
                    EarlySupportFlag.source_type == source_type,
                    EarlySupportFlag.status == "open",
                ))
                if winner is not None:
                    open_flags[key] = winner
            skipped += 1

    # Refresh in place while preserving staff notes, decisions and the identity of each flag.
    current = {student: (reason, ev) for student, source, reason, ev in candidates if source == "falling_scores"}
    updated = 0
    for (student, source), existing in open_flags.items():
        if source != "falling_scores":
            continue
        reason, evidence = current.get(student, ("No academic rule currently applies. Review this flag.", {}))
        signature = _evidence_sig(source, evidence)
        if existing.origin == "manual":
            if not evidence and "detected_declines" not in existing.evidence_json:
                continue
            declines = evidence.get("declines", [evidence] if evidence else [])
            detected = evidence.get("academic")
            evidence = {**existing.evidence_json, "detected_declines": declines}
            if detected:
                evidence["detected_academic"] = detected
            else:
                evidence.pop("detected_academic", None)
        elif not evidence:
            evidence = {"declines": []}
        if existing.evidence_json == evidence:
            continue
        # A reviewer may have closed the flag while the scan was calculating the evidence.
        await db.refresh(existing, with_for_update=True)
        if existing.status != "open":
            continue
        if existing.origin == "system":
            existing.reason = reason[:300]
        existing.evidence_json = evidence
        existing.evidence_signature = signature
        updated += 1

    if created or updated:
        await db.flush()
        await record_audit_event(
            db,
            school_id=sid,
            actor_user_id=actor_user_id,
            actor_context=actor_context,
            action="planning.support_flags.scanned",
            target_type="early_support_flag",
            target_id=str(sid),
            metadata={"created_count": created, "updated_count": updated, "skipped_duplicates": skipped},
        )
    return s.SupportFlagScanOut(created_count=created, skipped_duplicates=skipped)


async def scan_support_flags(db: AsyncSession, actor: TenantContext) -> s.SupportFlagScanOut:
    """Detect support concerns for students within `actor`'s authorized scope."""
    await writable(db, actor.school_id)
    campuses = await leadership_campuses(db, actor)
    if not campuses:
        raise HTTPException(403, "Only principals and owners can run support detection")
    students_meta = await _fetch_active_students_meta(db, actor.school_id, allowed_campuses=set(campuses))
    return await _scan_school_students(
        db,
        actor.school_id,
        students_meta,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
    )


async def scan_school_support_flags_system(
    db: AsyncSession, school_id: uuid.UUID
) -> s.SupportFlagScanOut:
    """Background-job entry point for scanning all active students in one school."""
    if not await can_write(db, school_id):
        return s.SupportFlagScanOut(created_count=0, skipped_duplicates=0)
    students_meta = await _fetch_active_students_meta(db, school_id)
    return await _scan_school_students(
        db,
        school_id,
        students_meta,
        actor_user_id=None,
        actor_context="worker",
    )


async def scan_all_schools_support_flags(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    enforce_runtime_role: bool = True,
) -> dict[str, int]:
    """Run Early Support Flag detection across every active writable school in isolated RLS transactions."""
    stats = {"schools_scanned": 0, "schools_skipped": 0, "schools_failed": 0, "created_count": 0, "skipped_duplicates": 0}
    async with session_factory() as session:
        school_ids = list(
            await session.scalars(select(School.id).where(School.status == "active"))
        )

    for sid in school_ids:
        try:
            async with session_factory() as session:
                async with session.begin():
                    await set_transaction_school_context(
                        session, sid, use_runtime_role=enforce_runtime_role
                    )
                    if not await can_write(session, sid):
                        stats["schools_skipped"] += 1
                        continue
                    res = await scan_school_support_flags_system(session, sid)
                    stats["schools_scanned"] += 1
                    stats["created_count"] += res.created_count
                    stats["skipped_duplicates"] += res.skipped_duplicates
        except Exception:
            stats["schools_failed"] += 1
            logger.exception("Early support flag background scan failed for school %s", sid)
    return stats
