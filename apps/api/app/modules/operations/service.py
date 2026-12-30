from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import campuses_in_scope, has_permission, writable
from app.core.tenancy import TenantContext
from app.modules.finance.funding_accounts import list_financial_accounts
from app.modules.finance.models import CashbookEntry, FinancialAccount
from app.modules.finance.schemas import CashbookEntryCreate
from app.modules.finance.service import create_cashbook_entry
from app.modules.operations import schemas as s
from app.modules.operations.models import (
    AssetMaintenanceLog,
    PickupGrant,
    PickupHandover,
    SchoolAsset,
    StockItem,
    StockMovement,
    TransportRider,
    TransportRoute,
    VisitorLog,
)
from app.modules.setup.models import ClassLevel, Section
from app.modules.staff.models import StaffProfile
from app.modules.students.models import Enrolment, Student, school_day
from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, User
from app.modules.timetable.models import SchoolRoom


async def school_local_today(db: AsyncSession, school_id: uuid.UUID) -> date:
    val = await db.scalar(select(school_day(school_id)))
    return val or date.today()


async def next_ops_code(
    db: AsyncSession, school_id: uuid.UUID, prefix: str, *, pad: int = 4
) -> str:
    """Generate a deterministic, collision-resistant school-scoped reference code."""
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"ops_seq:{school_id}:{prefix}", 0)))
    )
    from app.modules.setup.models import SchoolSetting

    key = f"ops_seq_{prefix.lower()}"
    row = await db.scalar(
        select(SchoolSetting)
        .where(SchoolSetting.school_id == school_id, SchoolSetting.key == key)
        .with_for_update()
    )
    if row is None:
        seq = 1
        row = SchoolSetting(school_id=school_id, key=key, value={"seq": seq}, version=1)
        db.add(row)
    else:
        seq = int((row.value or {}).get("seq", 0)) + 1
        row.value = {"seq": seq}
        row.version += 1
    await db.flush()
    return f"{prefix}-{str(seq).zfill(pad)}"


async def user_names_map(db: AsyncSession, user_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not user_ids:
        return {}
    rows = (
        await db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))
    ).all()
    return {uid: name for uid, name in rows}


async def is_school_owner(db: AsyncSession, actor: TenantContext) -> bool:
    """Return True only when the actor holds an active school-wide system 'owner' role."""
    today = date.today()
    row = await db.scalar(
        select(RoleGrant.id)
        .join(Role, and_(Role.school_id == actor.school_id, Role.id == RoleGrant.role_id))
        .where(
            RoleGrant.school_id == actor.school_id,
            RoleGrant.membership_id == actor.membership_id,
            RoleGrant.campus_id.is_(None),
            RoleGrant.section_id.is_(None),
            RoleGrant.subject_id.is_(None),
            Role.is_system.is_(True),
            Role.code == "owner",
            or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= today),
            or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= today),
        )
        .limit(1)
    )
    return row is not None


async def user_holds_system_role(
    db: AsyncSession, school_id: uuid.UUID, user_id: uuid.UUID, role_code: str
) -> bool:
    """Return True when the user holds an active system role (e.g. 'principal') in the school."""
    today = date.today()
    row = await db.scalar(
        select(RoleGrant.id)
        .join(Membership, and_(Membership.school_id == school_id, Membership.id == RoleGrant.membership_id))
        .join(Role, and_(Role.school_id == school_id, Role.id == RoleGrant.role_id))
        .where(
            RoleGrant.school_id == school_id,
            Membership.user_id == user_id,
            Membership.context_type == "staff",
            Membership.status == "active",
            Role.is_system.is_(True),
            Role.code == role_code,
            or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= today),
            or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= today),
        )
        .limit(1)
    )
    return row is not None


async def allowed_campuses_for_ops(
    db: AsyncSession, actor: TenantContext, *perms: str
) -> set[uuid.UUID] | None:
    """Return None for school-wide access, or set of authorized campus UUIDs."""
    for perm in perms:
        if await has_permission(db, actor, perm, require_school_wide=True):
            return None
    merged: set[uuid.UUID] = set()
    for perm in perms:
        scoped = await campuses_in_scope(db, actor, perm)
        if scoped is None:
            return None
        merged.update(scoped)
    return merged


async def require_ops_campus(db, actor, campus_id, *permissions, creating=False):
    allowed = await allowed_campuses_for_ops(db, actor, *permissions)
    if campus_id is None and creating and allowed is not None and len(allowed) == 1:
        campus_id = next(iter(allowed))
    if allowed is not None and (not allowed or (campus_id is not None and campus_id not in allowed)):
        raise HTTPException(403, "This record is outside your authorised campuses")
    if creating and campus_id is not None and not await db.scalar(
        select(Campus.id).where(Campus.school_id == actor.school_id, Campus.id == campus_id)
    ):
        raise HTTPException(422, "Choose a campus of this school")
    if creating and allowed is not None and campus_id is None:
        raise HTTPException(422, "Choose an authorised campus")
    return campus_id


async def list_operation_rooms(
    db: AsyncSession, actor: TenantContext
) -> list[s.OperationRoomOut]:
    campuses = await allowed_campuses_for_ops(
        db, actor, "setup.manage", "inventory.read", "assets.read", "library.read"
    )
    if campuses is not None and not campuses:
        return []
    rows = (
        await db.execute(
            select(SchoolRoom.id, SchoolRoom.name, SchoolRoom.campus_id, Campus.name)
            .outerjoin(Campus, and_(Campus.id == SchoolRoom.campus_id, Campus.school_id == actor.school_id))
            .where(SchoolRoom.school_id == actor.school_id)
            .order_by(SchoolRoom.name.asc())
        )
    ).all()
    return [
        s.OperationRoomOut(id=rid, name=rname, campus_id=cid, campus_name=cname or "")
        for rid, rname, cid, cname in rows if campuses is None or cid is None or cid in campuses
    ]


async def search_operation_students(
    db: AsyncSession,
    actor: TenantContext,
    *,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
) -> list[s.OperationStudentOptionOut]:
    campuses = await allowed_campuses_for_ops(
        db, actor, "students.read", "students.manage", "library.issue", "setup.manage"
    )
    stmt = (
        select(
            Student.id,
            Student.full_name,
            Student.admission_no,
            ClassLevel.name,
            Section.id,
            Section.name,
            Section.campus_id,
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
        .where(Student.school_id == actor.school_id, Student.status == "active")
    )
    if campuses is not None:
        if not campuses:
            return []
        stmt = stmt.where(or_(Section.campus_id.is_(None), Section.campus_id.in_(campuses)))
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Student.full_name.ilike(pat),
                Student.admission_no.ilike(pat),
            )
        )
    stmt = stmt.order_by(Student.full_name.asc()).limit(min(limit, 200)).offset(max(offset, 0))
    rows = (await db.execute(stmt)).all()
    return [
        s.OperationStudentOptionOut(
            id=sid,
            full_name=fname,
            admission_no=adm or "",
            class_name=cname or "",
            section_id=sec_id,
            section_name=sec_name or "",
            campus_id=cid,
        )
        for sid, fname, adm, cname, sec_id, sec_name, cid in rows
    ]


async def search_operation_staff(
    db: AsyncSession,
    actor: TenantContext,
    *,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
) -> list[s.OperationStaffOptionOut]:
    campuses = await allowed_campuses_for_ops(
        db, actor, "staff.read", "library.issue", "assets.assign", "inventory.issue", "setup.manage"
    )
    stmt = select(StaffProfile).where(
        StaffProfile.school_id == actor.school_id, StaffProfile.status == "active"
    )
    if campuses is not None:
        if not campuses:
            return []
        stmt = stmt.where(or_(StaffProfile.campus_id.is_(None), StaffProfile.campus_id.in_(campuses)))
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                StaffProfile.full_name.ilike(pat),
                StaffProfile.employee_code.ilike(pat),
                StaffProfile.designation.ilike(pat),
            )
        )
    stmt = stmt.order_by(StaffProfile.full_name.asc()).limit(min(limit, 200)).offset(max(offset, 0))
    rows = list(await db.scalars(stmt))
    return [
        s.OperationStaffOptionOut(
            id=st.id,
            full_name=st.full_name,
            employee_code=st.employee_code,
            designation=st.designation,
            campus_id=st.campus_id,
        )
        for st in rows
    ]


async def list_operation_financial_accounts(
    db: AsyncSession, actor: TenantContext
) -> list[s.OperationFinancialAccountOut]:
    await _require_finance_access(db, actor)
    accounts = await list_financial_accounts(db, actor.school_id, active_only=True,
                                             allowed=await campuses_in_scope(db, actor, "fees.collect"))
    return [
        s.OperationFinancialAccountOut(
            id=a.id,
            name=a.name,
            account_type=a.account_type,
            available_balance_paisa=a.available_balance_paisa,
        )
        for a in accounts.accounts
    ]


async def _require_finance_access(db: AsyncSession, actor: TenantContext) -> None:
    from app.core.entitlements import get_school_entitlements

    if "billing" not in (await get_school_entitlements(db, actor.school_id)).enabled_modules:
        raise HTTPException(403, "Billing is required to post or link expenses")
    if not await has_permission(db, actor, "fees.collect"):
        raise HTTPException(
            status_code=403,
            detail="Finance permission required to record or link cashbook transactions",
        )


async def list_operation_cashbook_expenses(
    db: AsyncSession,
    actor: TenantContext,
    *,
    q: str = "",
    limit: int = 50,
) -> list[s.OperationCashbookExpenseOut]:
    await _require_finance_access(db, actor)
    sid = actor.school_id
    campuses = await allowed_campuses_for_ops(
        db, actor, "fees.collect"
    )
    used_stock = select(StockMovement.cashbook_entry_id).where(
        StockMovement.school_id == sid, StockMovement.cashbook_entry_id.is_not(None)
    )
    used_assets = select(SchoolAsset.cashbook_entry_id).where(
        SchoolAsset.school_id == sid, SchoolAsset.cashbook_entry_id.is_not(None)
    )
    used_maint = select(AssetMaintenanceLog.cashbook_entry_id).where(
        AssetMaintenanceLog.school_id == sid, AssetMaintenanceLog.cashbook_entry_id.is_not(None)
    )
    stmt = (
        select(CashbookEntry, FinancialAccount.name)
        .outerjoin(
            FinancialAccount,
            and_(
                FinancialAccount.school_id == sid,
                FinancialAccount.id == CashbookEntry.financial_account_id,
            ),
        )
        .where(
            CashbookEntry.school_id == sid,
            CashbookEntry.entry_type == "expense",
            CashbookEntry.status == "posted",
            CashbookEntry.source_payment_id.is_(None), CashbookEntry.category != "salaries",
            CashbookEntry.id.not_in(used_stock),
            CashbookEntry.id.not_in(used_assets),
            CashbookEntry.id.not_in(used_maint),
        )
    )
    if campuses is not None:
        stmt = stmt.where(CashbookEntry.campus_id.in_(campuses))
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(CashbookEntry.description.ilike(pat), CashbookEntry.category.ilike(pat)))
    rows = (
        await db.execute(
            stmt.order_by(CashbookEntry.entry_date.desc(), CashbookEntry.created_at.desc()).limit(
                min(limit, 100)
            )
        )
    ).all()
    return [
        s.OperationCashbookExpenseOut(
            id=entry.id,
            entry_date=entry.entry_date,
            category=entry.category,
            amount_paisa=entry.amount_paisa,
            description=entry.description,
            financial_account_id=entry.financial_account_id,
            financial_account_name=acc_name or "",
        )
        for entry, acc_name in rows
    ]


async def apply_finance_link(
    db: AsyncSession,
    actor: TenantContext,
    finance: s.FinanceLinkInput,
    *,
    entry_type: str,
    category: str,
    default_description: str,
    campus_id: uuid.UUID | None = None,
    expected_amount_paisa: int | None = None,
) -> tuple[uuid.UUID | None, str]:
    """Create or link a cashbook entry without duplicating postings.

    Returns (cashbook_entry_id, payment_status).
    """
    if finance.mode == "none":
        return None, "not_required"
    if finance.mode == "pending":
        return None, "pending"
    await _require_finance_access(db, actor)
    sid = actor.school_id
    if finance.mode == "existing_entry":
        if not finance.existing_cashbook_entry_id:
            raise HTTPException(status_code=422, detail="Select an existing cashbook entry to link")
        entry = await db.scalar(
            select(CashbookEntry)
            .where(
                CashbookEntry.school_id == sid,
                CashbookEntry.id == finance.existing_cashbook_entry_id,
            )
            .with_for_update()
        )
        if entry is None:
            raise HTTPException(status_code=404, detail="Cashbook entry not found in this school")
        if entry.entry_type != entry_type:
            raise HTTPException(
                status_code=422,
                detail=f"Selected cashbook entry must be of type '{entry_type}'",
            )
        if entry.status != "posted":
            raise HTTPException(
                status_code=409,
                detail=f"Selected cashbook entry has status '{entry.status}' and cannot be linked",
            )
        campuses = await allowed_campuses_for_ops(
            db, actor, "fees.collect"
        )
        if campuses is not None and entry.campus_id not in campuses:
            raise HTTPException(status_code=403, detail="Cashbook entry belongs to another campus")
        already_linked = any(
            [
                await db.scalar(
                    select(StockMovement.id).where(
                        StockMovement.school_id == sid, StockMovement.cashbook_entry_id == entry.id
                    )
                ),
                await db.scalar(
                    select(SchoolAsset.id).where(
                        SchoolAsset.school_id == sid, SchoolAsset.cashbook_entry_id == entry.id
                    )
                ),
                await db.scalar(
                    select(AssetMaintenanceLog.id).where(
                        AssetMaintenanceLog.school_id == sid,
                        AssetMaintenanceLog.cashbook_entry_id == entry.id,
                    )
                ),
            ]
        )
        if already_linked:
            raise HTTPException(
                status_code=409,
                detail="This cashbook entry is already linked to another operational transaction",
            )
        if campus_id and entry.campus_id and entry.campus_id != campus_id:
            raise HTTPException(422, "The expense must belong to the same campus")
        if entry.source_payment_id or entry.category == "salaries":
            raise HTTPException(422, "Choose an independent operating expense")
        if expected_amount_paisa is not None and entry.amount_paisa != expected_amount_paisa:
            raise HTTPException(
                status_code=422,
                detail="The expense must match the full recorded cost",
            )
        return entry.id, "linked"

    # mode == "new_payment"
    if not finance.financial_account_id:
        raise HTTPException(status_code=422, detail="Select a payment account")
    if finance.amount_paisa is None and expected_amount_paisa:
        finance = finance.model_copy(update={"amount_paisa": expected_amount_paisa})
    if not finance.amount_paisa or finance.amount_paisa <= 0:
        raise HTTPException(status_code=422, detail="Payment amount must be greater than zero")
    if expected_amount_paisa is not None and finance.amount_paisa != expected_amount_paisa:
        raise HTTPException(422, "The payment must match the full recorded cost")
    pay_date = finance.payment_date or await school_local_today(db, sid)
    desc = (finance.description or default_description).strip()
    if finance.reference and finance.reference.strip():
        desc = f"{desc} (Ref: {finance.reference.strip()})"[:300]
    cb_row = await create_cashbook_entry(
        db,
        actor,
        CashbookEntryCreate(
            campus_id=campus_id,
            financial_account_id=finance.financial_account_id,
            entry_date=pay_date,
            entry_type=entry_type,  # type: ignore[arg-type]
            category=category,
            amount_paisa=finance.amount_paisa,
            description=desc,
        ),
    )
    return cb_row.id, "paid" if cb_row.status == "posted" else cb_row.status


# --- Transport, Authorised Pickup, Visitors (preserved + bug-fixed) ---


async def create_transport_route(
    db: AsyncSession, actor: TenantContext, body: s.TransportRouteCreate
) -> TransportRoute:
    await writable(db, actor.school_id)
    row = TransportRoute(school_id=actor.school_id, **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def list_transport_routes(db: AsyncSession, school_id: uuid.UUID) -> list[TransportRoute]:
    return list(await db.scalars(select(TransportRoute).where(TransportRoute.school_id == school_id)))


async def assign_transport_rider(
    db: AsyncSession, actor: TenantContext, body: s.TransportRiderCreate
) -> TransportRider:
    await writable(db, actor.school_id)
    row = TransportRider(school_id=actor.school_id, status="active", **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def end_transport_rider(
    db: AsyncSession, actor: TenantContext, rider_id: uuid.UUID
) -> TransportRider:
    await writable(db, actor.school_id)
    row = await db.scalar(
        select(TransportRider).where(
            TransportRider.school_id == actor.school_id, TransportRider.id == rider_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Transport rider not found")
    row.status = "ended"
    row.ends_on = await school_local_today(db, actor.school_id)
    await db.flush()
    return row


async def send_transport_delay_alert(
    db: AsyncSession, actor: TenantContext, route_id: uuid.UUID, body: s.TransportDelayAlertRequest
) -> s.TransportDelayAlertOut:
    today = await school_local_today(db, actor.school_id)
    active_riders = list(
        await db.scalars(
            select(TransportRider).where(
                TransportRider.school_id == actor.school_id,
                TransportRider.route_id == route_id,
                TransportRider.status == "active",
            )
        )
    )
    student_ids = [
        r.student_id for r in active_riders if r.ends_on is None or r.ends_on >= today
    ]
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.transport.delay_alert",
        target_type="transport_route",
        target_id=str(route_id),
        metadata={"notified_count": len(student_ids), "message": body.message},
    )
    return s.TransportDelayAlertOut(route_id=route_id, notified_student_ids=student_ids)


async def create_pickup_grant(
    db: AsyncSession, actor: TenantContext, body: s.PickupGrantCreate
) -> s.PickupGrantOut:
    await writable(db, actor.school_id)
    student = await db.scalar(
        select(Student).where(Student.school_id == actor.school_id, Student.id == body.student_id)
    )
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found in active school")
    row = PickupGrant(school_id=actor.school_id, status="active", **body.model_dump())
    db.add(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.pickup_grant.created",
        target_type="pickup_grant",
        target_id=str(row.id),
        metadata={"student_id": str(row.student_id)},
    )
    return s.PickupGrantOut(
        id=row.id,
        student_id=row.student_id,
        student_name=student.full_name,
        admission_no=student.admission_no or "",
        authorized_person_name=row.authorized_person_name,
        relationship=row.relationship,
        expires_at=row.expires_at,
        status=row.status,
    )


async def list_pickup_grants(
    db: AsyncSession, actor: TenantContext
) -> list[s.PickupGrantOut]:
    rows = (
        await db.execute(
            select(PickupGrant, Student.full_name, Student.admission_no, ClassLevel.name, Section.name)
            .join(
                Student,
                and_(Student.school_id == PickupGrant.school_id, Student.id == PickupGrant.student_id),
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
            .where(PickupGrant.school_id == actor.school_id)
            .order_by(PickupGrant.expires_at.desc())
            .limit(200)
        )
    ).all()
    now = datetime.now(UTC)
    out: list[s.PickupGrantOut] = []
    for grant, stu_name, adm, cls_name, sec_name in rows:
        eff_status = grant.status
        if eff_status == "active" and grant.expires_at < now:
            eff_status = "expired"
        out.append(
            s.PickupGrantOut(
                id=grant.id,
                student_id=grant.student_id,
                student_name=stu_name,
                admission_no=adm or "",
                class_name=cls_name or "",
                section_name=sec_name or "",
                authorized_person_name=grant.authorized_person_name,
                relationship=grant.relationship,
                expires_at=grant.expires_at,
                status=eff_status,
            )
        )
    return out


async def record_pickup_handover(
    db: AsyncSession, actor: TenantContext, grant_id: uuid.UUID, body: s.PickupHandoverRequest
) -> PickupHandover:
    await writable(db, actor.school_id)
    if not body.physical_id_checked:
        raise HTTPException(
            status_code=422,
            detail="Physical identity check must be explicitly confirmed before student handover",
        )
    grant = await db.scalar(
        select(PickupGrant).where(PickupGrant.school_id == actor.school_id, PickupGrant.id == grant_id)
    )
    if grant is None:
        raise HTTPException(status_code=404, detail="Pickup grant not found")
    now = datetime.now(UTC)
    if grant.status != "active" or grant.revoked_at is not None or grant.expires_at < now:
        raise HTTPException(
            status_code=403,
            detail="Pickup authority has expired or been revoked",
        )
    handover = PickupHandover(
        school_id=actor.school_id,
        grant_id=grant.id,
        physical_id_checked=True,
        handed_over_by_user_id=actor.user_id,
    )
    db.add(handover)
    await db.flush()
    return handover


async def check_in_visitor(
    db: AsyncSession, actor: TenantContext, body: s.VisitorCheckInRequest
) -> VisitorLog:
    await writable(db, actor.school_id)
    row = VisitorLog(school_id=actor.school_id, **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def check_out_visitor(
    db: AsyncSession, actor: TenantContext, visitor_id: uuid.UUID
) -> VisitorLog:
    await writable(db, actor.school_id)
    row = await db.scalar(
        select(VisitorLog)
        .where(VisitorLog.school_id == actor.school_id, VisitorLog.id == visitor_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Visitor record not found")
    if row.checked_out_at is not None:
        raise HTTPException(status_code=409, detail="Visitor has already been checked out")
    row.checked_out_at = datetime.now(UTC)
    await db.flush()
    return row


async def list_visitors(db: AsyncSession, school_id: uuid.UUID) -> list[VisitorLog]:
    return list(
        await db.scalars(
            select(VisitorLog)
            .where(VisitorLog.school_id == school_id)
            .order_by(VisitorLog.checked_in_at.desc())
        )
    )


async def operation_payments(db, actor, *, kind=None, record_id=None):
    # The same query serves the cashbook work list and the locked settlement path.
    await _require_finance_access(db, actor)
    allowed = await campuses_in_scope(db, actor, "fees.collect")
    sid = actor.school_id
    result = []
    for key, model, parent in (
        ("stock", StockMovement, StockItem),
        ("asset", SchoolAsset, SchoolAsset),
        ("repair", AssetMaintenanceLog, SchoolAsset),
    ):
        if kind and key != kind:
            continue
        stmt = select(model, parent.name, parent.campus_id).where(model.school_id == sid)
        if key != "asset":
            fk = model.item_id if key == "stock" else model.asset_id
            stmt = stmt.join(parent, and_(parent.school_id == sid, parent.id == fk))
        if key == "stock":
            rev = StockMovement.__table__.alias("reversals")
            stmt = stmt.where(model.source_type == "purchase", ~select(rev.c.id).where(
                rev.c.school_id == sid, rev.c.reversed_movement_id == model.id).exists())
        if allowed is not None:
            stmt = stmt.where(parent.campus_id.in_(allowed))
        if record_id:
            stmt = stmt.where(model.id == record_id).with_for_update(of=model)
        else:
            stmt = stmt.where(model.payment_status.in_(["pending", "pending_approval", "rejected", "reversed"]))
        for row, name, campus in await db.execute(stmt):
            if key == "stock":
                cost = int((row.unit_cost_paisa * row.quantity).to_integral_value()) if row.unit_cost_paisa is not None else None
                label = f"{name} · {row.reference_no or row.transaction_date}"
            elif key == "asset":
                cost, label = row.purchase_cost_paisa, f"{name} · {row.asset_tag}"
            else:
                cost, label = row.actual_cost_paisa, f"{name} · {row.issue}"
            info = s.OperationPayment(kind=key, id=row.id, label=label, amount_paisa=cost, status=row.payment_status)
            if record_id:
                return row, info, campus
            result.append(info)
    if record_id:
        raise HTTPException(404, "Purchase or repair unavailable")
    return result


async def settle_payment(db, actor, kind, record_id, finance):
    await writable(db, actor.school_id)
    if finance.mode not in ("existing_entry", "new_payment"):
        raise HTTPException(422, "Record a payment or link a posted expense")
    row, info, campus = await operation_payments(db, actor, kind=kind, record_id=record_id)
    if info.status not in ("pending", "rejected", "reversed"):
        raise HTTPException(409, "This record is already settled or waiting for approval")
    previous = row.cashbook_entry_id
    row.cashbook_entry_id, row.payment_status = await apply_finance_link(
        db, actor, finance, entry_type="expense",
        category={"stock": "inventory_purchase", "asset": "asset_purchase", "repair": "asset_maintenance"}[kind],
        default_description=info.label[:300], campus_id=campus, expected_amount_paisa=info.amount_paisa,
    )
    await db.flush()
    await record_audit_event(
        db, school_id=actor.school_id, actor_user_id=actor.user_id, actor_context=actor.context_type,
        action="operations.payment.recorded", target_type=kind, target_id=str(record_id),
        metadata={"cashbook_entry_id": str(row.cashbook_entry_id), "status": row.payment_status,
                  "previous_entry_id": str(previous) if previous else None},
    )
    info.status = row.payment_status
    return info
