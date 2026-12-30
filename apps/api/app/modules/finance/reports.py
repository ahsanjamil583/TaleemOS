"""School-wide monthly fee exports. Currency remains in integer paisa until display."""

import csv
import io
import textwrap
from datetime import date

from sqlalchemy import select, func

from app.modules.finance.models import BankSettlementLine, FeeInvoice, FeePayment, FeePaymentSubmission
from app.modules.finance.service import _build_simple_pdf
from app.modules.imports.parser import sanitize_csv_cell
from app.modules.setup.models import ClassLevel, Section
from app.modules.students.models import Student, Enrolment, school_day
from app.modules.tenancy.models import User


async def export_fees(db, sid, kind, fmt, period):
    start = date.fromisoformat(period + "-01")
    end = date(start.year + start.month // 12, start.month % 12 + 1, 1)
    if kind in ("collections", "accountants"):
        payment = FeePayment
        if kind == "collections":
            labels = ["Date", "Receipt", "Student", "Method", "Accountant", "Collected PKR"]
            stmt = (
                select(
                    payment.payment_date,
                    payment.receipt_number,
                    Student.full_name,
                    payment.payment_method,
                    User.full_name,
                    payment.amount_paisa,
                )
                .select_from(payment)
                .join(Student, Student.id == payment.student_id)
                .where(Student.school_id == sid)
                .order_by(payment.payment_date, payment.receipt_number)
            )
        else:
            labels = ["Accountant", "Method", "Receipts", "Collected PKR"]
            stmt = (
                select(User.full_name, payment.payment_method, func.count(), func.sum(payment.amount_paisa))
                .select_from(payment)
                .group_by(User.id, User.full_name, payment.payment_method)
                .order_by(User.full_name)
            )
        stmt = stmt.outerjoin(User, User.id == payment.created_by_user_id).where(
            payment.school_id == sid,
            payment.status == "confirmed",
            payment.payment_date >= start,
            payment.payment_date < end,
        )
    elif kind == "verification":
        labels = ["Payment date", "Reference", "Method", "Status", "Reviewer", "Amount PKR"]
        sub = FeePaymentSubmission
        stmt = (
            select(
                sub.payment_date,
                sub.transaction_reference,
                sub.payment_method,
                sub.status,
                User.full_name,
                sub.amount_paisa,
            )
            .outerjoin(User, User.id == sub.reviewed_by_user_id)
            .where(sub.school_id == sid, sub.payment_date >= start, sub.payment_date < end)
            .order_by(sub.payment_date)
        )
    elif kind == "reconciliation":
        labels = ["Date", "Reference", "Status", "Receipts", "Amount PKR"]
        line = BankSettlementLine
        stmt = (
            select(
                line.settlement_date,
                line.reference,
                line.match_status,
                func.string_agg(FeePayment.receipt_number, ", "),
                line.amount_paisa,
            )
            .outerjoin(FeePayment, (FeePayment.settlement_id == line.id) & (FeePayment.school_id == sid))
            .where(line.school_id == sid, line.settlement_date >= start, line.settlement_date < end)
            .group_by(line.id)
            .order_by(line.settlement_date)
        )
    else:
        labels = ["Challan", "Student", "Class", "Section", "Due", "Billed PKR", "Paid PKR", "Balance PKR"]
        inv = FeeInvoice
        stmt = (
            select(
                inv.invoice_number,
                Student.full_name,
                ClassLevel.name,
                Section.name,
                inv.due_date,
                inv.net_amount_paisa,
                inv.paid_paisa,
                inv.net_amount_paisa - inv.paid_paisa,
            )
            .select_from(inv)
            .join(Student, Student.id == inv.student_id)
            .join(Enrolment, Enrolment.id == inv.enrolment_id)
            .join(Section, Section.id == Enrolment.section_id)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .where(
                inv.school_id == sid,
                Student.school_id == sid,
                Enrolment.school_id == sid,
                Section.school_id == sid,
                ClassLevel.school_id == sid,
                inv.period_key == period,
                inv.status != "void",
            )
            .order_by(ClassLevel.sort_order, Section.name, Student.full_name)
        )
        if kind != "ledger":
            stmt = stmt.where(inv.net_amount_paisa > inv.paid_paisa)
        if kind == "overdue":
            stmt = stmt.where(inv.due_date < school_day(sid))
    rows = [labels]
    for row in await db.execute(stmt):
        rows.append(
            [
                f"{int(value) // 100}.{int(value) % 100:02d}"
                if label.endswith(" PKR")
                else " ".join(str(value if value is not None else "").split())
                for label, value in zip(labels, row, strict=True)
            ]
        )
    if fmt == "csv":
        stream = io.StringIO()
        csv.writer(stream).writerows([sanitize_csv_cell(value) for value in row] for row in rows)
        return stream.getvalue().encode("utf-8-sig")
    lines = [part for row in rows for part in textwrap.wrap(" | ".join(row), width=82)]
    return _build_simple_pdf(f"{kind.title()} - {period}", lines)
