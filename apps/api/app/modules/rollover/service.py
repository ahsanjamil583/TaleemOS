import uuid
from datetime import UTC, date, datetime

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.rollover import schemas as s
from app.modules.rollover.models import RolloverBatch, RolloverItem
from app.modules.setup.models import ClassLevel, Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Campus, SchoolYear


def validate_rollover_items(items: list[s.RolloverItemInput]) -> list[dict]:
    """Flag missing destinations and duplicate target section/roll-number collisions."""
    exceptions: list[dict] = []
    seen_targets: set[tuple[uuid.UUID, str]] = set()
    for it in items:
        if it.decision in ("promote", "retain"):
            if it.target_section_id is None or not (it.target_roll_no or "").strip():
                exceptions.append(
                    {
                        "student_id": str(it.student_id),
                        "error": "Missing destination section or roll number",
                    }
                )
            else:
                roll = it.target_roll_no.strip()
                key = (it.target_section_id, roll)
                if key in seen_targets:
                    exceptions.append(
                        {
                            "student_id": str(it.student_id),
                            "error": f"Duplicate target roll number {roll} in section",
                        }
                    )
                seen_targets.add(key)
    return exceptions


async def list_rollover_years(
    db: AsyncSession, school_id: uuid.UUID
) -> list[s.RolloverYearOut]:
    rows = list(
        await db.scalars(
            select(SchoolYear)
            .where(SchoolYear.school_id == school_id)
            .order_by(SchoolYear.starts_on.desc(), SchoolYear.code.desc())
        )
    )
    return [
        s.RolloverYearOut(
            id=y.id,
            code=y.code,
            name=y.name or y.code,
            starts_on=y.starts_on.isoformat(),
            ends_on=y.ends_on.isoformat(),
            is_current=bool(getattr(y, "is_current", False)),
        )
        for y in rows
    ]


async def list_rollover_candidates(
    db: AsyncSession, school_id: uuid.UUID, from_year_id: uuid.UUID
) -> list[s.RolloverCandidateOut]:
    rows = (
        await db.execute(
            select(
                Student.id,
                Student.admission_no,
                Student.full_name,
                Enrolment.id,
                Section.id,
                Section.name,
                ClassLevel.name,
                Enrolment.roll_no,
            )
            .select_from(Enrolment)
            .join(Student, (Student.id == Enrolment.student_id) & (Student.school_id == school_id))
            .join(Section, (Section.id == Enrolment.section_id) & (Section.school_id == school_id))
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .where(
                Enrolment.school_id == school_id,
                Enrolment.school_year_id == from_year_id,
                Enrolment.status == "active",
                Student.current_status == "active",
            )
            .order_by(ClassLevel.sort_order.asc(), Section.name.asc(), Enrolment.roll_no.asc(), Student.full_name.asc())
        )
    ).all()
    return [
        s.RolloverCandidateOut(
            student_id=r[0],
            admission_no=r[1],
            full_name=r[2],
            source_enrolment_id=r[3],
            section_id=r[4],
            section_name=r[5],
            class_name=r[6],
            roll_no=r[7],
        )
        for r in rows
    ]


async def list_rollover_sections(
    db: AsyncSession, school_id: uuid.UUID, year_id: uuid.UUID
) -> list[s.RolloverSectionOut]:
    rows = (
        await db.execute(
            select(Section.id, Section.code, Section.name, ClassLevel.name, Campus.name)
            .select_from(Section)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .outerjoin(Campus, Campus.id == Section.campus_id)
            .where(Section.school_id == school_id, Section.school_year_id == year_id)
            .order_by(ClassLevel.sort_order.asc(), Section.name.asc())
        )
    ).all()
    return [
        s.RolloverSectionOut(
            id=r[0],
            code=r[1],
            name=r[2],
            class_name=r[3],
            campus_name=r[4],
        )
        for r in rows
    ]


async def preview_rollover_batch(
    db: AsyncSession, actor: TenantContext, body: s.RolloverPreviewRequest
) -> s.RolloverBatchOut:
    sid = actor.school_id
    if body.from_year_id == body.to_year_id:
        raise HTTPException(
            status_code=422,
            detail="Source year and target year must be different.",
        )

    existing = await db.scalar(
        select(RolloverBatch).where(
            RolloverBatch.school_id == sid, RolloverBatch.batch_key == body.batch_key.strip()
        )
    )
    if existing is not None:
        items = list(
            await db.scalars(
                select(RolloverItem).where(
                    RolloverItem.school_id == sid, RolloverItem.batch_id == existing.id
                )
            )
        )
        return _batch_to_out(existing, items)

    exceptions = validate_rollover_items(body.items)
    batch = RolloverBatch(
        school_id=sid,
        batch_key=body.batch_key.strip(),
        from_year_id=body.from_year_id,
        to_year_id=body.to_year_id,
        version=1,
        status="draft",
        exceptions_json=exceptions,
        recovery_snapshot_json={"item_count": len(body.items)},
    )
    db.add(batch)
    await db.flush()

    item_rows: list[RolloverItem] = []
    for it in body.items:
        row = RolloverItem(
            school_id=sid,
            batch_id=batch.id,
            student_id=it.student_id,
            source_enrolment_id=it.source_enrolment_id,
            decision=it.decision,
            target_section_id=it.target_section_id,
            target_roll_no=(it.target_roll_no or "").strip() or None,
        )
        db.add(row)
        item_rows.append(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="rollover.batch.previewed",
        target_type="rollover_batch",
        target_id=str(batch.id),
        metadata={"batch_key": batch.batch_key, "items": len(item_rows), "exceptions": len(exceptions)},
    )
    return _batch_to_out(batch, item_rows)


async def delete_draft_batch(
    db: AsyncSession, actor: TenantContext, batch_id: uuid.UUID
) -> None:
    sid = actor.school_id
    batch = await db.scalar(
        select(RolloverBatch)
        .where(RolloverBatch.school_id == sid, RolloverBatch.id == batch_id)
        .with_for_update()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Rollover batch not found")
    if batch.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft rollover batches can be deleted.")
    await db.execute(
        delete(RolloverItem).where(RolloverItem.school_id == sid, RolloverItem.batch_id == batch.id)
    )
    await db.delete(batch)
    await db.flush()


async def commit_rollover_batch(
    db: AsyncSession, actor: TenantContext, batch_id: uuid.UUID
) -> s.RolloverBatchOut:
    sid = actor.school_id
    batch = await db.scalar(
        select(RolloverBatch)
        .where(RolloverBatch.school_id == sid, RolloverBatch.id == batch_id)
        .with_for_update()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Rollover batch not found")
    items = list(
        await db.scalars(
            select(RolloverItem)
            .where(RolloverItem.school_id == sid, RolloverItem.batch_id == batch.id)
            .with_for_update()
        )
    )
    if batch.status == "committed":
        return _batch_to_out(batch, items)
    if batch.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft batches can be committed.")
    if batch.exceptions_json:
        raise HTTPException(
            status_code=409,
            detail="Resolve all rollover exceptions before committing batch",
        )

    today = date.today()
    for it in items:
        src_enr = await db.scalar(
            select(Enrolment)
            .where(Enrolment.school_id == sid, Enrolment.id == it.source_enrolment_id)
            .with_for_update()
        )
        if src_enr:
            src_enr.ends_on = today
            src_enr.status = "completed"

        if it.decision in ("promote", "retain") and it.target_section_id and it.target_roll_no:
            new_enr = Enrolment(
                school_id=sid,
                student_id=it.student_id,
                section_id=it.target_section_id,
                school_year_id=batch.to_year_id,
                roll_no=it.target_roll_no,
                starts_on=today,
                status="active",
            )
            db.add(new_enr)
            await db.flush()
            it.new_enrolment_id = new_enr.id
        elif it.decision in ("graduate", "transfer", "withdraw"):
            student = await db.scalar(
                select(Student).where(Student.school_id == sid, Student.id == it.student_id)
            )
            if student:
                new_status = (
                    "graduated"
                    if it.decision == "graduate"
                    else "transferred"
                    if it.decision == "transfer"
                    else "withdrawn"
                )
                student.status = new_status
                if hasattr(student, "current_status"):
                    student.current_status = new_status

    batch.status = "committed"
    batch.committed_by_user_id = actor.user_id
    batch.committed_at = datetime.now(UTC)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="rollover.batch.committed",
        target_type="rollover_batch",
        target_id=str(batch.id),
        revision=batch.version,
        metadata={"batch_key": batch.batch_key, "items": len(items)},
    )
    return _batch_to_out(batch, items)


async def reverse_rollover_batch(
    db: AsyncSession, actor: TenantContext, batch_id: uuid.UUID
) -> s.RolloverBatchOut:
    sid = actor.school_id
    batch = await db.scalar(
        select(RolloverBatch)
        .where(RolloverBatch.school_id == sid, RolloverBatch.id == batch_id)
        .with_for_update()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Rollover batch not found")
    if batch.status != "committed":
        raise HTTPException(status_code=409, detail="Only committed batches can be reversed")

    items = list(
        await db.scalars(
            select(RolloverItem)
            .where(RolloverItem.school_id == sid, RolloverItem.batch_id == batch.id)
            .with_for_update()
        )
    )
    for it in items:
        if it.new_enrolment_id:
            await db.execute(
                delete(Enrolment).where(
                    Enrolment.school_id == sid, Enrolment.id == it.new_enrolment_id
                )
            )
            it.new_enrolment_id = None
        src_enr = await db.scalar(
            select(Enrolment).where(Enrolment.school_id == sid, Enrolment.id == it.source_enrolment_id)
        )
        if src_enr:
            src_enr.ends_on = None
            src_enr.status = "active"
        student = await db.scalar(
            select(Student).where(Student.school_id == sid, Student.id == it.student_id)
        )
        if student:
            student.status = "active"
            if hasattr(student, "current_status"):
                student.current_status = "active"

    batch.status = "reversed"
    batch.reversed_at = datetime.now(UTC)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="rollover.batch.reversed",
        target_type="rollover_batch",
        target_id=str(batch.id),
        revision=batch.version,
        metadata={"batch_key": batch.batch_key, "items": len(items)},
    )
    return _batch_to_out(batch, items)


async def list_rollover_batches(db: AsyncSession, school_id: uuid.UUID) -> list[s.RolloverBatchOut]:
    batches = list(
        await db.scalars(
            select(RolloverBatch)
            .where(RolloverBatch.school_id == school_id)
            .order_by(RolloverBatch.created_at.desc())
        )
    )
    out = []
    for b in batches:
        items = list(
            await db.scalars(
                select(RolloverItem).where(
                    RolloverItem.school_id == school_id, RolloverItem.batch_id == b.id
                )
            )
        )
        out.append(_batch_to_out(b, items))
    return out


def _batch_to_out(batch: RolloverBatch, items: list[RolloverItem]) -> s.RolloverBatchOut:
    return s.RolloverBatchOut(
        id=batch.id,
        school_id=batch.school_id,
        batch_key=batch.batch_key,
        from_year_id=batch.from_year_id,
        to_year_id=batch.to_year_id,
        version=batch.version,
        status=batch.status,
        exceptions_json=batch.exceptions_json,
        committed_at=batch.committed_at,
        reversed_at=batch.reversed_at,
        items=[
            s.RolloverItemOut(
                id=it.id,
                student_id=it.student_id,
                source_enrolment_id=it.source_enrolment_id,
                decision=it.decision,
                target_section_id=it.target_section_id,
                target_roll_no=it.target_roll_no,
                new_enrolment_id=it.new_enrolment_id,
            )
            for it in items
        ],
    )
