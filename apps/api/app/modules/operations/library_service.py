from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission, writable
from app.core.tenancy import TenantContext
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.notifications.messages import ParentNotice, send_notice
from app.modules.operations import schemas as s
from app.modules.operations.models import (
    LibraryCopy,
    LibraryLoan,
    LibraryLoanRenewal,
    LibraryReminder,
    LibraryTitle,
)
from app.modules.operations.service import (
    allowed_campuses_for_ops,
    apply_finance_link,
    next_ops_code,
    school_local_today,
    user_names_map,
)
from app.modules.setup.models import ClassLevel, SchoolSetting, Section
from app.modules.staff.models import StaffProfile
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Membership
from app.modules.timetable.models import SchoolRoom

LIB_SETTINGS_KEY = "library_settings"
DEFAULT_LIB_SETTINGS = {
    "default_loan_days": 7,
    "max_active_student_loans": 3,
    "max_active_staff_loans": 5,
    "max_renewals": 2,
    "overdue_reminders_enabled": True,
    "overdue_fines_enabled": False,
}


async def get_library_settings(db: AsyncSession, school_id: uuid.UUID) -> s.LibrarySettingsOut:
    row = await db.scalar(
        select(SchoolSetting).where(
            SchoolSetting.school_id == school_id, SchoolSetting.key == LIB_SETTINGS_KEY
        )
    )
    raw = row.value if row and isinstance(row.value, dict) else {}
    return s.LibrarySettingsOut(
        default_loan_days=int(raw.get("default_loan_days", DEFAULT_LIB_SETTINGS["default_loan_days"])),
        max_active_student_loans=int(
            raw.get("max_active_student_loans", DEFAULT_LIB_SETTINGS["max_active_student_loans"])
        ),
        max_active_staff_loans=int(
            raw.get("max_active_staff_loans", DEFAULT_LIB_SETTINGS["max_active_staff_loans"])
        ),
        max_renewals=int(raw.get("max_renewals", DEFAULT_LIB_SETTINGS["max_renewals"])),
        overdue_reminders_enabled=bool(
            raw.get("overdue_reminders_enabled", DEFAULT_LIB_SETTINGS["overdue_reminders_enabled"])
        ),
        overdue_fines_enabled=bool(
            raw.get("overdue_fines_enabled", DEFAULT_LIB_SETTINGS["overdue_fines_enabled"])
        ),
        version=row.version if row else 0,
    )


async def update_library_settings(
    db: AsyncSession, actor: TenantContext, body: s.LibrarySettingsUpdate
) -> s.LibrarySettingsOut:
    await writable(db, actor.school_id)
    val = body.model_dump()
    row = await db.scalar(
        select(SchoolSetting)
        .where(SchoolSetting.school_id == actor.school_id, SchoolSetting.key == LIB_SETTINGS_KEY)
        .with_for_update()
    )
    if row is None:
        row = SchoolSetting(school_id=actor.school_id, key=LIB_SETTINGS_KEY, value=val, version=1)
        db.add(row)
    else:
        row.value = val
        row.version += 1
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.library.settings_updated",
        target_type="school_setting",
        target_id=LIB_SETTINGS_KEY,
        metadata={**val, "version": row.version},
    )
    return s.LibrarySettingsOut(**val, version=row.version)


async def get_library_dashboard(db: AsyncSession, school_id: uuid.UUID) -> s.LibraryDashboardOut:
    today = await school_local_today(db, school_id)
    total_titles = int(
        await db.scalar(
            select(func.count(LibraryTitle.id)).where(
                LibraryTitle.school_id == school_id, LibraryTitle.status == "active"
            )
        )
        or 0
    )
    copy_counts = (
        await db.execute(
            select(LibraryCopy.status, func.count(LibraryCopy.id))
            .where(LibraryCopy.school_id == school_id)
            .group_by(LibraryCopy.status)
        )
    ).all()
    by_status = {st: int(cnt) for st, cnt in copy_counts}
    overdue_loans = int(
        await db.scalar(
            select(func.count(LibraryLoan.id)).where(
                LibraryLoan.school_id == school_id,
                LibraryLoan.status == "active",
                LibraryLoan.due_on < today,
            )
        )
        or 0
    )
    return s.LibraryDashboardOut(
        total_titles=total_titles,
        total_copies=sum(by_status.values()),
        available_copies=by_status.get("available", 0),
        issued_copies=by_status.get("on_loan", 0),
        overdue_loans=overdue_loans,
        lost_copies=by_status.get("lost", 0),
        damaged_copies=by_status.get("damaged", 0),
    )


async def _title_copy_counts(
    db: AsyncSession, school_id: uuid.UUID, title_ids: set[uuid.UUID]
) -> dict[uuid.UUID, tuple[int, int, int]]:
    if not title_ids:
        return {}
    rows = (
        await db.execute(
            select(LibraryCopy.title_id, LibraryCopy.status, func.count(LibraryCopy.id))
            .where(LibraryCopy.school_id == school_id, LibraryCopy.title_id.in_(title_ids))
            .group_by(LibraryCopy.title_id, LibraryCopy.status)
        )
    ).all()
    agg: dict[uuid.UUID, list[int]] = {tid: [0, 0, 0] for tid in title_ids}
    for tid, st, cnt in rows:
        agg[tid][0] += int(cnt)
        if st == "available":
            agg[tid][1] += int(cnt)
        elif st == "on_loan":
            agg[tid][2] += int(cnt)
    return {tid: (v[0], v[1], v[2]) for tid, v in agg.items()}


async def create_library_title(
    db: AsyncSession, actor: TenantContext, body: s.LibraryTitleCreate
) -> s.LibraryTitleOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    clean_isbn = body.isbn.strip() if body.isbn and body.isbn.strip() else None
    if clean_isbn:
        dup_isbn = await db.scalar(
            select(LibraryTitle.id).where(
                LibraryTitle.school_id == sid,
                func.lower(LibraryTitle.isbn) == clean_isbn.lower(),
            )
        )
        if dup_isbn is not None:
            raise HTTPException(
                status_code=409,
                detail=f"A book with ISBN '{clean_isbn}' already exists in the catalogue",
            )
    if not body.confirm_duplicate:
        dup_title = await db.scalar(
            select(LibraryTitle.id).where(
                LibraryTitle.school_id == sid,
                func.lower(LibraryTitle.title) == body.title.strip().lower(),
                func.lower(LibraryTitle.author) == body.author.strip().lower(),
            )
        )
        if dup_title is not None:
            raise HTTPException(
                status_code=409,
                detail="A book with the same title and author already exists. Confirm if registering a new edition.",
            )

    row = LibraryTitle(
        school_id=sid,
        title=body.title.strip(),
        author=body.author.strip(),
        isbn=clean_isbn,
        category=body.category.strip(),
        publisher=body.publisher.strip() if body.publisher else None,
        edition=body.edition.strip() if body.edition else None,
        publication_year=body.publication_year,
        shelf_location=body.shelf_location.strip() if body.shelf_location else None,
        description=body.description.strip() if body.description else None,
        status="active",
    )
    db.add(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.library.title_created",
        target_type="library_title",
        target_id=str(row.id),
        metadata={"title": row.title, "author": row.author, "isbn": row.isbn},
    )
    return s.LibraryTitleOut(
        id=row.id,
        title=row.title,
        author=row.author,
        isbn=row.isbn,
        category=row.category,
        publisher=row.publisher,
        edition=row.edition,
        publication_year=row.publication_year,
        shelf_location=row.shelf_location,
        description=row.description,
        status=row.status,
    )


async def update_library_title(
    db: AsyncSession, actor: TenantContext, title_id: uuid.UUID, body: s.LibraryTitleUpdate
) -> s.LibraryTitleOut:
    await writable(db, actor.school_id)
    row = await db.scalar(
        select(LibraryTitle).where(LibraryTitle.school_id == actor.school_id, LibraryTitle.id == title_id)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Library title not found")
    data = body.model_dump(exclude_unset=True)
    for field, val in data.items():
        setattr(row, field, val.strip() if isinstance(val, str) else val)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.library.title_updated",
        target_type="library_title",
        target_id=str(row.id),
        metadata={"status": row.status},
    )
    counts = await _title_copy_counts(db, actor.school_id, {row.id})
    tot, avail, issued = counts.get(row.id, (0, 0, 0))
    return s.LibraryTitleOut(
        id=row.id,
        title=row.title,
        author=row.author,
        isbn=row.isbn,
        category=row.category,
        publisher=row.publisher,
        edition=row.edition,
        publication_year=row.publication_year,
        shelf_location=row.shelf_location,
        description=row.description,
        status=row.status,
        total_copies=tot,
        available_copies=avail,
        issued_copies=issued,
    )


async def list_library_titles(
    db: AsyncSession,
    school_id: uuid.UUID,
    *,
    q: str = "",
    status_filter: str = "active",
    category: str = "",
    limit: int = 50,
    offset: int = 0,
) -> list[s.LibraryTitleOut]:
    stmt = select(LibraryTitle).where(LibraryTitle.school_id == school_id)
    if status_filter and status_filter != "all":
        stmt = stmt.where(LibraryTitle.status == status_filter)
    if category.strip():
        stmt = stmt.where(LibraryTitle.category == category.strip())
    if q.strip():
        pat = f"%{q.strip()}%"
        barcode_title_ids = select(LibraryCopy.title_id).where(
            LibraryCopy.school_id == school_id, LibraryCopy.barcode.ilike(pat)
        )
        stmt = stmt.where(
            or_(
                LibraryTitle.title.ilike(pat),
                LibraryTitle.author.ilike(pat),
                LibraryTitle.isbn.ilike(pat),
                LibraryTitle.id.in_(barcode_title_ids),
            )
        )
    stmt = stmt.order_by(LibraryTitle.title.asc()).limit(min(limit, 200)).offset(max(offset, 0))
    rows = list(await db.scalars(stmt))
    counts = await _title_copy_counts(db, school_id, {r.id for r in rows})
    return [
        s.LibraryTitleOut(
            id=r.id,
            title=r.title,
            author=r.author,
            isbn=r.isbn,
            category=r.category,
            publisher=r.publisher,
            edition=r.edition,
            publication_year=r.publication_year,
            shelf_location=r.shelf_location,
            description=r.description,
            status=r.status,
            total_copies=counts.get(r.id, (0, 0, 0))[0],
            available_copies=counts.get(r.id, (0, 0, 0))[1],
            issued_copies=counts.get(r.id, (0, 0, 0))[2],
        )
        for r in rows
    ]


async def create_library_copies(
    db: AsyncSession, actor: TenantContext, body: s.LibraryCopyCreate
) -> list[s.LibraryCopyOut]:
    await writable(db, actor.school_id)
    sid = actor.school_id
    title = await db.scalar(
        select(LibraryTitle).where(LibraryTitle.school_id == sid, LibraryTitle.id == body.title_id)
    )
    if title is None:
        raise HTTPException(status_code=404, detail="Library book title not found")
    room_name = ""
    if body.room_id is not None:
        room = await db.scalar(
            select(SchoolRoom).where(SchoolRoom.school_id == sid, SchoolRoom.id == body.room_id)
        )
        if room is None:
            raise HTTPException(status_code=404, detail="Selected room not found in this school")
        await _check_copy_room(db, actor, room.id, "library.manage_catalogue")
        room_name = room.name

    if body.barcode and body.barcode.strip() and body.quantity > 1:
        raise HTTPException(
            status_code=422,
            detail="Leave barcode blank to auto-generate unique barcodes when adding multiple copies",
        )

    created: list[LibraryCopy] = []
    init_status = "damaged" if body.condition == "damaged" else "available"
    for _ in range(body.quantity):
        code = (
            body.barcode.strip()
            if body.barcode and body.barcode.strip()
            else await next_ops_code(db, sid, f"LIB-{date.today().year}")
        )
        copy = LibraryCopy(
            school_id=sid,
            title_id=title.id,
            barcode=code,
            status=init_status,
            purchase_date=body.purchase_date,
            purchase_cost_paisa=body.purchase_cost_paisa,
            room_id=body.room_id,
            shelf_location=(body.shelf_location.strip() if body.shelf_location else title.shelf_location),
            condition=body.condition,
            condition_notes=body.condition_notes.strip() if body.condition_notes else None,
        )
        try:
            async with db.begin_nested():
                db.add(copy)
                await db.flush()
        except IntegrityError as exc:
            raise HTTPException(
                status_code=409,
                detail=f"Barcode '{code}' already exists in this school",
            ) from exc
        created.append(copy)

    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.library.copies_added",
        target_type="library_title",
        target_id=str(title.id),
        metadata={"count": len(created), "barcodes": [c.barcode for c in created]},
    )
    return [
        s.LibraryCopyOut(
            id=c.id,
            title_id=c.title_id,
            title=title.title,
            author=title.author,
            isbn=title.isbn,
            barcode=c.barcode,
            status=c.status,
            purchase_date=c.purchase_date,
            purchase_cost_paisa=c.purchase_cost_paisa,
            room_id=c.room_id,
            room_name=room_name,
            shelf_location=c.shelf_location,
            condition=c.condition,
            condition_notes=c.condition_notes,
        )
        for c in created
    ]


async def list_library_copies(
    db: AsyncSession,
    actor: TenantContext,
    *,
    q: str = "",
    status_filter: str = "all",
    title_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[s.LibraryCopyOut]:
    school_id = actor.school_id
    stmt = (
        select(LibraryCopy, LibraryTitle.title, LibraryTitle.author, LibraryTitle.isbn, SchoolRoom.name)
        .join(
            LibraryTitle,
            and_(LibraryTitle.school_id == LibraryCopy.school_id, LibraryTitle.id == LibraryCopy.title_id),
        )
        .outerjoin(
            SchoolRoom,
            and_(SchoolRoom.school_id == LibraryCopy.school_id, SchoolRoom.id == LibraryCopy.room_id),
        )
        .where(LibraryCopy.school_id == school_id)
    )
    campuses = await allowed_campuses_for_ops(
        db, actor, "library.read", "library.issue", "library.manage_catalogue", "setup.manage")
    if campuses is not None:
        stmt = stmt.where(or_(SchoolRoom.campus_id.is_(None), SchoolRoom.campus_id.in_(campuses)))
    if status_filter and status_filter != "all":
        stmt = stmt.where(LibraryCopy.status == status_filter)
    if title_id is not None:
        stmt = stmt.where(LibraryCopy.title_id == title_id)
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                LibraryCopy.barcode.ilike(pat),
                LibraryTitle.title.ilike(pat),
                LibraryTitle.author.ilike(pat),
                LibraryTitle.isbn.ilike(pat),
            )
        )
    stmt = stmt.order_by(LibraryTitle.title.asc(), LibraryCopy.barcode.asc()).limit(min(limit, 300)).offset(max(offset, 0))
    rows = (await db.execute(stmt)).all()
    return [
        s.LibraryCopyOut(
            id=c.id,
            title_id=c.title_id,
            title=t,
            author=a,
            isbn=isbn,
            barcode=c.barcode,
            status=c.status,
            purchase_date=c.purchase_date,
            purchase_cost_paisa=c.purchase_cost_paisa,
            room_id=c.room_id,
            room_name=rname or "",
            shelf_location=c.shelf_location,
            condition=c.condition,
            condition_notes=c.condition_notes,
        )
        for c, t, a, isbn, rname in rows
    ]


async def _check_copy_room(db, actor, room_id, *perms):
    if room_id:
        campuses = await allowed_campuses_for_ops(db, actor, *perms, "setup.manage")
        if campuses is not None:
            campus = await db.scalar(select(SchoolRoom.campus_id).where(
                SchoolRoom.school_id == actor.school_id, SchoolRoom.id == room_id))
            if campus and campus not in campuses:
                raise HTTPException(403, "Copy belongs to another campus")


async def _check_loan_scope(db, actor, loan, *perms):
    campuses = await allowed_campuses_for_ops(db, actor, *perms, "setup.manage")
    if campuses is None:
        return
    sid = actor.school_id
    room = await db.scalar(select(LibraryCopy.room_id).where(
        LibraryCopy.school_id == sid, LibraryCopy.id == loan.copy_id))
    await _check_copy_room(db, actor, room, *perms)
    if loan.borrower_type == "student":
        borrower = select(Enrolment.student_id).join(Section, and_(
            Section.school_id == sid, Section.id == Enrolment.section_id)).where(
            Enrolment.school_id == sid, Enrolment.student_id == loan.borrower_id,
            Enrolment.status == "active", Section.campus_id.in_(campuses))
    else:
        borrower = select(StaffProfile.id).where(
            StaffProfile.school_id == sid, StaffProfile.id == loan.borrower_id,
            or_(StaffProfile.campus_id.is_(None), StaffProfile.campus_id.in_(campuses)))
    if not await db.scalar(borrower):
        raise HTTPException(403, "Borrower is outside your authorised campuses")


async def recover_library_copy(
    db: AsyncSession, actor: TenantContext, copy_id: uuid.UUID, body: s.LibraryCopyRecoverRequest
) -> s.LibraryCopyOut:
    await writable(db, actor.school_id)
    copy = await db.scalar(
        select(LibraryCopy)
        .where(LibraryCopy.school_id == actor.school_id, LibraryCopy.id == copy_id)
        .with_for_update()
    )
    if copy is None:
        raise HTTPException(status_code=404, detail="Library copy not found")
    await _check_copy_room(db, actor, copy.room_id, "library.manage_losses")
    if copy.status == "on_loan":
        raise HTTPException(status_code=409, detail="Cannot recover or retire a copy that is currently on loan")
    prev_status = copy.status
    if body.action == "restore_available":
        if body.condition == "damaged":
            raise HTTPException(status_code=422, detail="Restored copies must have condition 'good' or 'fair'")
        copy.status = "available"
    else:
        copy.status = "retired"
    copy.condition = body.condition
    copy.condition_notes = body.notes.strip()
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.library.copy_recovered",
        target_type="library_copy",
        target_id=str(copy.id),
        metadata={"previous_status": prev_status, "new_status": copy.status, "notes": body.notes.strip()},
    )
    rows = await list_library_copies(db, actor, title_id=copy.title_id)
    return next(r for r in rows if r.id == copy.id)


async def issue_library_loan(
    db: AsyncSession, actor: TenantContext, body: s.LibraryLoanIssueRequest
) -> s.LibraryLoanOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    settings = await get_library_settings(db, sid)
    today = await school_local_today(db, sid)
    issued_on = body.issued_on or today
    due_on = body.due_on or (issued_on + timedelta(days=settings.default_loan_days))
    if due_on < issued_on:
        raise HTTPException(status_code=422, detail="Due date cannot precede issue date")

    # Validate borrower belongs to school, is active, and within actor campus scope.
    campuses = await allowed_campuses_for_ops(db, actor, "library.issue", "students.manage", "setup.manage")
    if body.borrower_type == "student":
        stu = await db.scalar(
            select(Student).where(Student.school_id == sid, Student.id == body.borrower_id)
        )
        if stu is None:
            raise HTTPException(status_code=404, detail="Student not found in this school")
        if stu.status != "active":
            raise HTTPException(status_code=409, detail="Inactive students cannot borrow library books")
        if campuses is not None:
            enr_campus = await db.scalar(
                select(Section.campus_id)
                .join(Enrolment, and_(Enrolment.school_id == Section.school_id, Enrolment.section_id == Section.id))
                .where(
                    Enrolment.school_id == sid,
                    Enrolment.student_id == stu.id,
                    Enrolment.status == "active",
                )
                .limit(1)
            )
            if enr_campus not in campuses:
                raise HTTPException(status_code=403, detail="Student belongs to another campus")
        active_cnt = int(
            await db.scalar(
                select(func.count(LibraryLoan.id)).where(
                    LibraryLoan.school_id == sid,
                    LibraryLoan.borrower_type == "student",
                    LibraryLoan.borrower_id == body.borrower_id,
                    LibraryLoan.status == "active",
                )
            )
            or 0
        )
        if active_cnt >= settings.max_active_student_loans:
            raise HTTPException(
                status_code=409,
                detail=f"Student has reached the maximum of {settings.max_active_student_loans} active loan(s)",
            )
    else:
        stf = await db.scalar(
            select(StaffProfile).where(StaffProfile.school_id == sid, StaffProfile.id == body.borrower_id)
        )
        if stf is None:
            raise HTTPException(status_code=404, detail="Staff member not found in this school")
        if stf.status != "active":
            raise HTTPException(status_code=409, detail="Inactive staff cannot borrow library books")
        if campuses is not None and stf.campus_id is not None and stf.campus_id not in campuses:
            raise HTTPException(status_code=403, detail="Staff member belongs to another campus")
        active_cnt = int(
            await db.scalar(
                select(func.count(LibraryLoan.id)).where(
                    LibraryLoan.school_id == sid,
                    LibraryLoan.borrower_type == "staff",
                    LibraryLoan.borrower_id == body.borrower_id,
                    LibraryLoan.status == "active",
                )
            )
            or 0
        )
        if active_cnt >= settings.max_active_staff_loans:
            raise HTTPException(
                status_code=409,
                detail=f"Staff member has reached the maximum of {settings.max_active_staff_loans} active loan(s)",
            )

    copy = await db.scalar(
        select(LibraryCopy)
        .where(LibraryCopy.school_id == sid, LibraryCopy.id == body.copy_id)
        .with_for_update()
    )
    if copy is None:
        raise HTTPException(status_code=404, detail="Library copy not found")
    await _check_copy_room(db, actor, copy.room_id, "library.issue", "students.manage")
    if copy.status != "available":
        raise HTTPException(status_code=409, detail=f"Library copy cannot be issued (status: {copy.status})")

    copy.status = "on_loan"
    loan = LibraryLoan(
        school_id=sid,
        copy_id=copy.id,
        borrower_type=body.borrower_type,
        borrower_id=body.borrower_id,
        issued_on=issued_on,
        due_on=due_on,
        issued_by_user_id=actor.user_id,
        status="active",
    )
    try:
        async with db.begin_nested():
            db.add(loan)
            await db.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Library copy is already on an active loan") from exc

    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.library.loan_issued",
        target_type="library_loan",
        target_id=str(loan.id),
        metadata={
            "copy_id": str(copy.id),
            "barcode": copy.barcode,
            "borrower_type": body.borrower_type,
            "borrower_id": str(body.borrower_id),
            "due_on": str(due_on),
        },
    )
    rows = await _hydrate_loans(db, sid, [loan])
    return rows[0]


async def _hydrate_loans(
    db: AsyncSession, school_id: uuid.UUID, loans: list[LibraryLoan]
) -> list[s.LibraryLoanOut]:
    if not loans:
        return []
    today = await school_local_today(db, school_id)
    copy_ids = {ln.copy_id for ln in loans}
    loan_ids = {ln.id for ln in loans}
    stu_ids = {ln.borrower_id for ln in loans if ln.borrower_type == "student"}
    stf_ids = {ln.borrower_id for ln in loans if ln.borrower_type == "staff"}
    user_ids: set[uuid.UUID] = set()
    for ln in loans:
        if ln.issued_by_user_id:
            user_ids.add(ln.issued_by_user_id)
        if ln.returned_by_user_id:
            user_ids.add(ln.returned_by_user_id)

    copy_rows = (
        await db.execute(
            select(LibraryCopy.id, LibraryCopy.barcode, LibraryTitle.id, LibraryTitle.title)
            .join(
                LibraryTitle,
                and_(LibraryTitle.school_id == LibraryCopy.school_id, LibraryTitle.id == LibraryCopy.title_id),
            )
            .where(LibraryCopy.school_id == school_id, LibraryCopy.id.in_(copy_ids))
        )
    ).all()
    copy_map = {cid: (bc, tid, title) for cid, bc, tid, title in copy_rows}

    stu_map: dict[uuid.UUID, tuple[str, str, str, str]] = {}
    if stu_ids:
        stu_rows = (
            await db.execute(
                select(Student.id, Student.full_name, Student.admission_no, ClassLevel.name, Section.name)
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
                .where(Student.school_id == school_id, Student.id.in_(stu_ids))
            )
        ).all()
        for sid_, fname, adm, cname, sname in stu_rows:
            stu_map[sid_] = (fname, adm or "", cname or "", sname or "")

    stf_map: dict[uuid.UUID, tuple[str, str, str]] = {}
    if stf_ids:
        for st in await db.scalars(
            select(StaffProfile).where(StaffProfile.school_id == school_id, StaffProfile.id.in_(stf_ids))
        ):
            stf_map[st.id] = (st.full_name, st.employee_code or "", st.designation or "")

    ren_rows = list(
        await db.scalars(
            select(LibraryLoanRenewal)
            .where(LibraryLoanRenewal.school_id == school_id, LibraryLoanRenewal.loan_id.in_(loan_ids))
            .order_by(LibraryLoanRenewal.renewed_at.asc())
        )
    )
    for rn in ren_rows:
        if rn.renewed_by_user_id:
            user_ids.add(rn.renewed_by_user_id)
    names = await user_names_map(db, user_ids)

    ren_by_loan: dict[uuid.UUID, list[s.LibraryRenewalHistoryOut]] = {}
    for rn in ren_rows:
        ren_by_loan.setdefault(rn.loan_id, []).append(
            s.LibraryRenewalHistoryOut(
                id=rn.id,
                previous_due_on=rn.previous_due_on,
                new_due_on=rn.new_due_on,
                renewed_by_name=names.get(rn.renewed_by_user_id, "Staff") if rn.renewed_by_user_id else "Staff",
                reason=rn.reason,
                renewed_at=rn.renewed_at,
            )
        )

    out: list[s.LibraryLoanOut] = []
    for ln in loans:
        bc, tid, title = copy_map.get(ln.copy_id, ("", None, ""))
        if ln.borrower_type == "student":
            bname, bident, cname, sname = stu_map.get(ln.borrower_id, ("Student", "", "", ""))
        else:
            bname, bident, sname = stf_map.get(ln.borrower_id, ("Staff", "", ""))
            cname = ""
        overdue = max(0, (today - ln.due_on).days) if ln.status == "active" and ln.due_on < today else 0
        out.append(
            s.LibraryLoanOut(
                id=ln.id,
                copy_id=ln.copy_id,
                title_id=tid,
                book_title=title,
                barcode=bc,
                borrower_type=ln.borrower_type,
                borrower_id=ln.borrower_id,
                borrower_name=bname,
                borrower_identifier=bident,
                class_name=cname,
                section_name=sname,
                issued_on=ln.issued_on,
                due_on=ln.due_on,
                returned_at=ln.returned_at,
                status=ln.status,
                days_overdue=overdue,
                issued_by_name=names.get(ln.issued_by_user_id, "Staff") if ln.issued_by_user_id else "Staff",
                returned_by_name=names.get(ln.returned_by_user_id) if ln.returned_by_user_id else None,
                return_condition=ln.return_condition,
                return_remarks=ln.return_remarks,
                renewal_count=ln.renewal_count,
                last_reminder_sent_at=ln.last_reminder_sent_at,
                renewals=ren_by_loan.get(ln.id, []),
            )
        )
    return out


async def list_library_loans(
    db: AsyncSession,
    actor: TenantContext,
    *,
    status_filter: str = "active",
    borrower_type: str = "",
    q: str = "",
    overdue_only: bool = False,
    due_today_only: bool = False,
    title_id: uuid.UUID | None = None,
    copy_id: uuid.UUID | None = None,
    borrower_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[s.LibraryLoanOut]:
    sid = actor.school_id
    today = await school_local_today(db, sid)
    can_manage_loans = any(
        [
            await has_permission(db, actor, "library.issue"),
            await has_permission(db, actor, "library.return"),
            await has_permission(db, actor, "library.manage_catalogue"),
            await has_permission(db, actor, "setup.manage"),
            await has_permission(db, actor, "students.manage"),
        ]
    )

    stmt = (
        select(LibraryLoan)
        .join(
            LibraryCopy,
            and_(LibraryCopy.school_id == LibraryLoan.school_id, LibraryCopy.id == LibraryLoan.copy_id),
        )
        .join(
            LibraryTitle,
            and_(LibraryTitle.school_id == LibraryCopy.school_id, LibraryTitle.id == LibraryCopy.title_id),
        )
        .where(LibraryLoan.school_id == sid)
    )
    if not can_manage_loans:
        # Teacher / read-only staff sees only their own borrowed books.
        own_staff_id = await db.scalar(
            select(StaffProfile.id).where(
                StaffProfile.school_id == sid, StaffProfile.membership_id == actor.membership_id
            )
        )
        if own_staff_id is None:
            return []
        stmt = stmt.where(
            LibraryLoan.borrower_type == "staff",
            LibraryLoan.borrower_id == own_staff_id,
        )
    else:
        campuses = await allowed_campuses_for_ops(
            db, actor, "library.read", "library.issue", "library.return", "library.manage_catalogue", "setup.manage"
        )
        if campuses is not None:
            stu_scope = (
                select(Enrolment.student_id)
                .join(Section, and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id))
                .where(
                    Enrolment.school_id == sid,
                    Enrolment.status == "active",
                    Section.campus_id.in_(campuses),
                )
            )
            stf_scope = select(StaffProfile.id).where(
                StaffProfile.school_id == sid,
                or_(StaffProfile.campus_id.is_(None), StaffProfile.campus_id.in_(campuses)),
            )
            stmt = stmt.where(
                or_(
                    and_(LibraryLoan.borrower_type == "student", LibraryLoan.borrower_id.in_(stu_scope)),
                    and_(LibraryLoan.borrower_type == "staff", LibraryLoan.borrower_id.in_(stf_scope)),
                )
            )

    if status_filter and status_filter != "all":
        stmt = stmt.where(LibraryLoan.status == status_filter)
    if borrower_type in ("student", "staff"):
        stmt = stmt.where(LibraryLoan.borrower_type == borrower_type)
    if overdue_only:
        stmt = stmt.where(LibraryLoan.status == "active", LibraryLoan.due_on < today)
    if due_today_only:
        stmt = stmt.where(LibraryLoan.status == "active", LibraryLoan.due_on == today)
    if title_id is not None:
        stmt = stmt.where(LibraryCopy.title_id == title_id)
    if copy_id is not None:
        stmt = stmt.where(LibraryLoan.copy_id == copy_id)
    if borrower_id is not None:
        stmt = stmt.where(LibraryLoan.borrower_id == borrower_id)
    if from_date is not None:
        stmt = stmt.where(LibraryLoan.issued_on >= from_date)
    if to_date is not None:
        stmt = stmt.where(LibraryLoan.issued_on <= to_date)
    if q.strip():
        pat = f"%{q.strip()}%"
        stu_match = select(Student.id).where(
            Student.school_id == sid, or_(Student.full_name.ilike(pat), Student.admission_no.ilike(pat))
        )
        stf_match = select(StaffProfile.id).where(
            StaffProfile.school_id == sid, StaffProfile.full_name.ilike(pat)
        )
        stmt = stmt.where(
            or_(
                LibraryCopy.barcode.ilike(pat),
                LibraryTitle.title.ilike(pat),
                and_(LibraryLoan.borrower_type == "student", LibraryLoan.borrower_id.in_(stu_match)),
                and_(LibraryLoan.borrower_type == "staff", LibraryLoan.borrower_id.in_(stf_match)),
            )
        )
    stmt = stmt.order_by(LibraryLoan.issued_on.desc(), LibraryLoan.due_on.asc()).limit(min(limit, 300)).offset(max(offset, 0))
    loans = list(await db.scalars(stmt))
    return await _hydrate_loans(db, sid, loans)


async def return_library_loan(
    db: AsyncSession,
    actor: TenantContext,
    loan_id: uuid.UUID,
    body: s.LibraryLoanReturnRequest | None = None,
) -> s.LibraryLoanOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    req = body or s.LibraryLoanReturnRequest()
    loan = await db.scalar(
        select(LibraryLoan)
        .where(LibraryLoan.school_id == sid, LibraryLoan.id == loan_id)
        .with_for_update()
    )
    if loan is None:
        raise HTTPException(status_code=404, detail="Library loan not found")
    await _check_loan_scope(db, actor, loan, "library.return", "students.manage")
    if loan.status != "active" or loan.returned_at is not None:
        raise HTTPException(status_code=409, detail="Loan has already been closed")

    copy = await db.scalar(
        select(LibraryCopy).where(LibraryCopy.school_id == sid, LibraryCopy.id == loan.copy_id).with_for_update()
    )
    if copy is not None:
        if req.return_condition == "damaged":
            copy.status = "damaged"
            copy.condition = "damaged"
            copy.condition_notes = req.remarks.strip() if req.remarks else "Returned damaged"
        else:
            copy.status = "available"
            copy.condition = "good"

    loan.status = "returned"
    loan.returned_at = datetime.now(UTC)
    loan.returned_by_user_id = actor.user_id
    loan.return_condition = req.return_condition
    loan.return_remarks = req.remarks.strip() if req.remarks else None
    await db.flush()

    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.library.loan_returned",
        target_type="library_loan",
        target_id=str(loan.id),
        metadata={"condition": req.return_condition, "remarks": loan.return_remarks},
    )
    return (await _hydrate_loans(db, sid, [loan]))[0]


async def mark_library_loan_lost(
    db: AsyncSession, actor: TenantContext, loan_id: uuid.UUID, body: s.LibraryLoanLostRequest
) -> s.LibraryLoanOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    loan = await db.scalar(
        select(LibraryLoan)
        .where(LibraryLoan.school_id == sid, LibraryLoan.id == loan_id)
        .with_for_update()
    )
    if loan is None:
        raise HTTPException(status_code=404, detail="Library loan not found")
    await _check_loan_scope(db, actor, loan, "library.manage_losses")
    if loan.status != "active" or loan.returned_at is not None:
        raise HTTPException(status_code=409, detail="Loan is already closed")

    if body.fine_amount_paisa is not None:
        settings = await get_library_settings(db, sid)
        if not settings.overdue_fines_enabled:
            raise HTTPException(status_code=403, detail="Library fines are disabled in Library Settings")
        if not body.financial_account_id:
            raise HTTPException(status_code=422, detail="Select a financial account to record the fine")
        await apply_finance_link(
            db,
            actor,
            s.FinanceLinkInput(
                mode="new_payment",
                financial_account_id=body.financial_account_id,
                amount_paisa=body.fine_amount_paisa,
                description=f"Lost library book fine (loan {str(loan.id)[:8]})",
            ),
            entry_type="other_income",
            category="library_fine",
            default_description="Lost library book fine",
        )

    copy = await db.scalar(
        select(LibraryCopy).where(LibraryCopy.school_id == sid, LibraryCopy.id == loan.copy_id).with_for_update()
    )
    if copy is not None:
        copy.status = "lost"
        copy.condition_notes = body.remarks.strip()

    loan.status = "lost"
    loan.returned_at = datetime.now(UTC)
    loan.returned_by_user_id = actor.user_id
    loan.return_remarks = body.remarks.strip()
    await db.flush()

    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.library.loan_lost",
        target_type="library_loan",
        target_id=str(loan.id),
        metadata={"remarks": loan.return_remarks, "fine_amount_paisa": body.fine_amount_paisa},
    )
    return (await _hydrate_loans(db, sid, [loan]))[0]


async def renew_library_loan(
    db: AsyncSession, actor: TenantContext, loan_id: uuid.UUID, body: s.LibraryLoanRenewRequest
) -> s.LibraryLoanOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    settings = await get_library_settings(db, sid)
    today = await school_local_today(db, sid)
    loan = await db.scalar(
        select(LibraryLoan)
        .where(LibraryLoan.school_id == sid, LibraryLoan.id == loan_id)
        .with_for_update()
    )
    if loan is None:
        raise HTTPException(status_code=404, detail="Library loan not found")
    await _check_loan_scope(db, actor, loan, "library.renew", "library.issue")
    if loan.status != "active" or loan.returned_at is not None:
        raise HTTPException(status_code=409, detail="Only active loans can be renewed")
    if loan.renewal_count >= settings.max_renewals:
        raise HTTPException(
            status_code=409,
            detail=f"Renewal limit ({settings.max_renewals}) reached for this loan",
        )
    new_due = body.new_due_on or (max(loan.due_on, today) + timedelta(days=settings.default_loan_days))
    if new_due <= loan.due_on:
        raise HTTPException(status_code=422, detail="New due date must be after the current due date")

    prev_due = loan.due_on
    loan.due_on = new_due
    loan.renewal_count += 1
    db.add(
        LibraryLoanRenewal(
            school_id=sid,
            loan_id=loan.id,
            previous_due_on=prev_due,
            new_due_on=new_due,
            renewed_by_user_id=actor.user_id,
            reason=body.reason.strip(),
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.library.loan_renewed",
        target_type="library_loan",
        target_id=str(loan.id),
        metadata={"previous_due_on": str(prev_due), "new_due_on": str(new_due), "reason": body.reason.strip()},
    )
    return (await _hydrate_loans(db, sid, [loan]))[0]


async def send_overdue_reminder(
    db: AsyncSession, actor: TenantContext, loan_id: uuid.UUID
) -> s.LibraryReminderOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    settings = await get_library_settings(db, sid)
    if not settings.overdue_reminders_enabled:
        raise HTTPException(status_code=403, detail="Overdue reminders are disabled in Library Settings")

    today = await school_local_today(db, sid)
    loan = await db.scalar(
        select(LibraryLoan)
        .where(LibraryLoan.school_id == sid, LibraryLoan.id == loan_id)
        .with_for_update()
    )
    if loan is None:
        raise HTTPException(status_code=404, detail="Library loan not found")
    await _check_loan_scope(db, actor, loan, "library.send_reminders")
    if loan.status != "active" or loan.due_on >= today:
        raise HTTPException(status_code=409, detail="Reminders can only be sent for active overdue loans")
    if loan.last_reminder_sent_at is not None and loan.last_reminder_sent_at.date() == datetime.now(UTC).date():
        raise HTTPException(status_code=409, detail="A reminder was already sent for this loan today")

    hydrated = (await _hydrate_loans(db, sid, [loan]))[0]
    msg = (
        f"Library book '{hydrated.book_title}' ({hydrated.barcode}) was due on {loan.due_on} "
        f"({hydrated.days_overdue} day(s) overdue). Please return it to the library."
    )
    recipient_label = hydrated.borrower_name
    recipient_type = "staff" if loan.borrower_type == "staff" else "student_guardian"

    if loan.borrower_type == "staff":
        mid = await db.scalar(
            select(StaffProfile.membership_id).where(
                StaffProfile.school_id == sid, StaffProfile.id == loan.borrower_id
            )
        )
        if mid is not None:
            await send_notice(
                db,
                sid,
                ("library_loan", loan.id),
                "Overdue Library Book Reminder",
                staff=[mid],
                staff_body=msg,
            )
    else:
        g_rows = (
            await db.execute(
                select(Guardian.id, Guardian.user_id, Guardian.full_name)
                .join(
                    StudentGuardianLink,
                    and_(
                        StudentGuardianLink.school_id == Guardian.school_id,
                        StudentGuardianLink.guardian_id == Guardian.id,
                    ),
                )
                .where(
                    StudentGuardianLink.school_id == sid,
                    StudentGuardianLink.student_id == loan.borrower_id,
                    StudentGuardianLink.verified_at.is_not(None),
                    StudentGuardianLink.revoked_at.is_(None),
                    Guardian.user_id.is_not(None),
                )
            )
        ).all()
        if g_rows:
            recipient_label = ", ".join(name for _, _, name in g_rows)
            await send_notice(
                db,
                sid,
                ("library_loan", loan.id),
                "Overdue Library Book Reminder",
                parents=[
                    ParentNotice(guardian_id=gid, student_id=loan.borrower_id, body=msg)
                    for gid, _, _ in g_rows
                ],
            )

    rem = LibraryReminder(
        school_id=sid,
        loan_id=loan.id,
        recipient_type=recipient_type,
        recipient_label=recipient_label[:160],
        channel="in_app",
        sent_by_user_id=actor.user_id,
        message_preview=msg[:300],
    )
    db.add(rem)
    loan.last_reminder_sent_at = datetime.now(UTC)
    await db.flush()
    names = await user_names_map(db, {actor.user_id})
    return s.LibraryReminderOut(
        id=rem.id,
        loan_id=rem.loan_id,
        recipient_type=rem.recipient_type,
        recipient_label=rem.recipient_label,
        channel=rem.channel,
        sent_by_name=names.get(actor.user_id, "Staff"),
        sent_at=rem.sent_at,
        message_preview=rem.message_preview,
    )


async def list_library_reminders(
    db: AsyncSession, school_id: uuid.UUID, loan_id: uuid.UUID | None = None
) -> list[s.LibraryReminderOut]:
    stmt = select(LibraryReminder).where(LibraryReminder.school_id == school_id)
    if loan_id is not None:
        stmt = stmt.where(LibraryReminder.loan_id == loan_id)
    rows = list(await db.scalars(stmt.order_by(LibraryReminder.sent_at.desc()).limit(200)))
    names = await user_names_map(db, {r.sent_by_user_id for r in rows if r.sent_by_user_id})
    return [
        s.LibraryReminderOut(
            id=r.id,
            loan_id=r.loan_id,
            recipient_type=r.recipient_type,
            recipient_label=r.recipient_label,
            channel=r.channel,
            sent_by_name=names.get(r.sent_by_user_id, "Staff") if r.sent_by_user_id else "Staff",
            sent_at=r.sent_at,
            message_preview=r.message_preview,
        )
        for r in rows
    ]


async def export_library_csv(
    db: AsyncSession, actor: TenantContext, report_type: str
) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    if report_type == "catalogue":
        w.writerow(["Title", "Author", "ISBN", "Category", "Status", "Total Copies", "Available", "Issued"])
        for t in await list_library_titles(db, actor.school_id, status_filter="all", limit=200):
            w.writerow([t.title, t.author, t.isbn or "", t.category, t.status, t.total_copies, t.available_copies, t.issued_copies])
    elif report_type in ("available", "lost_damaged"):
        st = "available" if report_type == "available" else "all"
        copies = await list_library_copies(db, actor, status_filter=st, limit=300)
        if report_type == "lost_damaged":
            copies = [c for c in copies if c.status in ("lost", "damaged")]
        w.writerow(["Barcode", "Title", "Author", "Status", "Condition", "Room", "Shelf"])
        for c in copies:
            w.writerow([c.barcode, c.title, c.author, c.status, c.condition, c.room_name, c.shelf_location or ""])
    else:
        st_map = {"issued": "active", "overdue": "active", "history": "all"}
        loans = await list_library_loans(
            db,
            actor,
            status_filter=st_map.get(report_type, "all"),
            overdue_only=(report_type == "overdue"),
            limit=300,
        )
        w.writerow(["Book Title", "Barcode", "Borrower", "Type", "Issued On", "Due On", "Status", "Days Overdue", "Returned At"])
        for ln in loans:
            w.writerow([
                ln.book_title, ln.barcode, ln.borrower_name, ln.borrower_type,
                ln.issued_on, ln.due_on, ln.status, ln.days_overdue, ln.returned_at or "",
            ])
    return buf.getvalue()
