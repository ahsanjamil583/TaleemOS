import uuid

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.admissions.models import Application, Enquiry
from app.modules.attendance.models import AttendanceMark, AttendanceRegister
from app.modules.dashboards import schemas as s
from app.modules.documents.models import IssuedDocument
from app.modules.finance.models import BankSettlementLine, CashbookEntry, FeeInvoice
from app.modules.finance.service import campus_financial_report
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, school_day


async def get_owner_overview(
    db: AsyncSession,
    school_id: uuid.UUID,
    period_key: str,
    campus_id: uuid.UUID | None = None,
) -> s.OwnerOverviewOut:
    enr_stmt = select(func.count()).select_from(Enrolment).join(
        Section, and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id)
    ).where(Enrolment.school_id == school_id, Enrolment.status == "active")
    if campus_id:
        enr_stmt = enr_stmt.where(Section.campus_id == campus_id)
    active_enrolments = int((await db.scalar(enr_stmt)) or 0)

    att_stmt = (
        # A pupil counts once even if the school takes several registers a day.
        select(func.count(AttendanceMark.enrolment_id.distinct()))
        .select_from(AttendanceMark)
        .join(
            AttendanceRegister,
            and_(
                AttendanceRegister.school_id == AttendanceMark.school_id,
                AttendanceRegister.id == AttendanceMark.register_id,
            ),
        )
        .where(
            AttendanceMark.school_id == school_id,
            AttendanceRegister.register_date == school_day(school_id),
            AttendanceMark.status.in_(["P", "L", "H"]),
        )
    )
    present_today = int((await db.scalar(att_stmt)) or 0)

    pending_admissions = int(
        (
            await db.scalar(
                select(func.count())
                .select_from(Application)
                .where(Application.school_id == school_id, Application.student_id.is_(None))
            )
        )
        or 0
    )

    open_invoices = list(
        await db.scalars(
            select(FeeInvoice).where(
                FeeInvoice.school_id == school_id, FeeInvoice.status.in_(["issued", "partial"])
            )
        )
    )
    outstanding_dues = sum(max(0, inv.net_amount_paisa - inv.paid_paisa) for inv in open_invoices)

    report = await campus_financial_report(db, school_id, period_key)
    rows = (
        [r for r in report.rows if r.campus_id == campus_id]
        if campus_id is not None
        else report.rows
    )
    receipts = sum(r.receipts_paisa for r in rows)
    other_income = sum(r.other_income_paisa for r in rows)
    expenses = sum(r.expenses_paisa for r in rows)
    refunds = sum(r.refunds_paisa for r in rows)
    net = sum(r.net_paisa for r in rows)

    return s.OwnerOverviewOut(
        period_key=period_key,
        campus_id=campus_id,
        active_enrolments=active_enrolments,
        attendance_present_today=present_today,
        pending_admissions=pending_admissions,
        outstanding_dues_paisa=outstanding_dues,
        receipts_paisa=receipts,
        other_income_paisa=other_income,
        expenses_paisa=expenses,
        refunds_paisa=refunds,
        net_paisa=net,
        campus_breakdown=rows,
    )


async def get_reception_queue(db: AsyncSession, school_id: uuid.UUID) -> s.ReceptionQueueOut:
    open_enquiries = int(
        (
            await db.scalar(
                select(func.count())
                .select_from(Enquiry)
                .where(Enquiry.school_id == school_id, Enquiry.stage != "enrolled")
            )
        )
        or 0
    )
    pending_admissions = int(
        (
            await db.scalar(
                select(func.count())
                .select_from(Application)
                .where(Application.school_id == school_id, Application.student_id.is_(None))
            )
        )
        or 0
    )
    issued_docs = int(
        (
            await db.scalar(
                select(func.count())
                .select_from(IssuedDocument)
                .where(IssuedDocument.school_id == school_id, IssuedDocument.status == "issued")
            )
        )
        or 0
    )
    return s.ReceptionQueueOut(
        open_enquiries=open_enquiries,
        pending_admissions=pending_admissions,
        issued_documents_count=issued_docs,
    )


async def get_accounts_queue(
    db: AsyncSession, school_id: uuid.UUID, period_key: str
) -> s.AccountsQueueOut:
    open_invoices = list(
        await db.scalars(
            select(FeeInvoice).where(
                FeeInvoice.school_id == school_id, FeeInvoice.status.in_(["issued", "partial"])
            )
        )
    )
    outstanding_dues = sum(max(0, inv.net_amount_paisa - inv.paid_paisa) for inv in open_invoices)

    entries = [
        e
        for e in await db.scalars(select(CashbookEntry).where(CashbookEntry.school_id == school_id))
        if e.entry_date.strftime("%Y-%m") == period_key
    ]
    total_collections = sum(
        e.amount_paisa for e in entries if e.status == "posted" and e.entry_type == "receipt"
    )
    pending_expenses = sum(1 for e in entries if e.status == "pending_approval")
    unmatched = int(
        (
            await db.scalar(
                select(func.count())
                .select_from(BankSettlementLine)
                .where(
                    BankSettlementLine.school_id == school_id,
                    BankSettlementLine.match_status == "unmatched",
                )
            )
        )
        or 0
    )
    return s.AccountsQueueOut(
        period_key=period_key,
        total_collections_paisa=total_collections,
        outstanding_dues_paisa=outstanding_dues,
        pending_expense_approvals=pending_expenses,
        unmatched_bank_settlements=unmatched,
    )
