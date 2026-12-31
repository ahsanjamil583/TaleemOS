import uuid

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenancy import TenantContext
from app.modules.admissions.models import Application, Enquiry
from app.modules.attendance.models import AttendanceMark, AttendanceRegister
from app.modules.dashboards import schemas as s
from app.modules.dashboards.teacher_service import get_teacher_dashboard  # noqa: F401
from app.modules.documents.models import IssuedDocument
from app.modules.finance.funding_accounts import list_financial_accounts
from app.modules.finance.models import BankSettlementLine, CashbookEntry, FeeInvoice
from app.modules.finance.scope import campus_enrolments
from app.modules.finance.service import campus_financial_report, payroll_obligations
from app.modules.guardians.models import StudentGuardianLink
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, Student, school_day


async def get_owner_overview(
    db: AsyncSession,
    school_id: uuid.UUID,
    period_key: str,
    campus_id: uuid.UUID | None = None,
) -> s.OwnerOverviewOut:
    allowed = {campus_id} if campus_id else None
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
    if allowed is not None:
        att_stmt = att_stmt.where(AttendanceMark.enrolment_id.in_(campus_enrolments(school_id, allowed)))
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
                FeeInvoice.school_id == school_id, FeeInvoice.status.in_(["issued", "partial"]),
                FeeInvoice.enrolment_id.in_(campus_enrolments(school_id, allowed)) if allowed is not None else True
            )
        )
    )
    outstanding_dues = sum(max(0, inv.net_amount_paisa - inv.paid_paisa) for inv in open_invoices)

    if allowed is not None:
        pending_admissions = 0  # Applications do not carry campus attribution.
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

    fa_summary = await list_financial_accounts(db, school_id, allowed=allowed, active_only=True)
    account_balances = [
        s.AccountBalanceRow(
            id=a.id,
            name=a.name,
            account_type=a.account_type,
            available_balance_paisa=a.available_balance_paisa,
        )
        for a in fa_summary.accounts
    ]
    month_salary_entries = [
        e
        for e in await db.scalars(
            select(CashbookEntry).where(
                CashbookEntry.school_id == school_id,
                CashbookEntry.status == "posted",
                CashbookEntry.category.in_(["salaries", "salary_reversal"]),
                CashbookEntry.campus_id.in_(allowed) if allowed is not None else True,
            )
        )
        if e.entry_date.strftime("%Y-%m") == period_key
    ]
    salaries_paid = (
        sum(e.amount_paisa for e in month_salary_entries if e.entry_type == "expense")
        - sum(e.amount_paisa for e in month_salary_entries if e.entry_type == "salary_reversal")
    )
    outstanding_salaries, pending_payroll_approval = await payroll_obligations(db, school_id, allowed)
    insufficient_funds_alert = (
        fa_summary.total_available_paisa < 0
        or fa_summary.total_available_paisa < outstanding_salaries
    )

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
        total_available_funds_paisa=fa_summary.total_available_paisa,
        account_balances=account_balances,
        salaries_paid_paisa=salaries_paid,
        outstanding_salaries_paisa=outstanding_salaries,
        pending_payroll_approval_count=pending_payroll_approval,
        insufficient_funds_alert=insufficient_funds_alert,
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
    active_students = int(
        (
            await db.scalar(
                select(func.count())
                .select_from(Student)
                .where(Student.school_id == school_id, Student.status == "active")
            )
        )
        or 0
    )
    pending_guardian_verifications = int(
        (
            await db.scalar(
                select(func.count())
                .select_from(StudentGuardianLink)
                .where(
                    StudentGuardianLink.school_id == school_id,
                    StudentGuardianLink.verification_status == "pending",
                    StudentGuardianLink.revoked_at.is_(None),
                )
            )
        )
        or 0
    )
    return s.ReceptionQueueOut(
        open_enquiries=open_enquiries,
        pending_admissions=pending_admissions,
        issued_documents_count=issued_docs,
        active_students_count=active_students,
        pending_guardian_verifications=pending_guardian_verifications,
    )


async def get_accounts_queue(
    db: AsyncSession, school_id: uuid.UUID, period_key: str, *, allowed=None
) -> s.AccountsQueueOut:
    open_invoices = list(
        await db.scalars(
            select(FeeInvoice).where(
                FeeInvoice.school_id == school_id, FeeInvoice.status.in_(["issued", "partial"]),
                FeeInvoice.enrolment_id.in_(campus_enrolments(school_id, allowed)) if allowed is not None else True
            )
        )
    )
    outstanding_dues = sum(max(0, inv.net_amount_paisa - inv.paid_paisa) for inv in open_invoices)

    entries = [
        e
        for e in await db.scalars(select(CashbookEntry).where(CashbookEntry.school_id == school_id))
        if e.entry_date.strftime("%Y-%m") == period_key and (allowed is None or e.campus_id in allowed)
    ]
    total_collections = sum(
        e.amount_paisa for e in entries if e.status == "posted" and e.entry_type == "receipt"
    )
    pending_expenses = sum(1 for e in entries if e.status == "pending_approval")
    unmatched = 0 if allowed is not None else int(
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
