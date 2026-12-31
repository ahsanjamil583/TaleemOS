"""Secure allowlisted Advanced Report Builder service (Phases 3 & 4)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.entitlements import get_school_entitlements
from app.core.policy import has_permission
from app.core.tenancy import TenantContext
from app.modules.attendance.models import AttendanceMark
from app.modules.exams.models import ResultSnapshot
from app.modules.finance.models import FeeInvoice, FeePayment
from app.modules.forms import schemas as s
from app.modules.forms.models import CustomFormSubmission, SavedReportDefinition
from app.modules.operations.models import StockItem, TransportRoute
from app.modules.payroll.models import Payslip
from app.modules.staff.models import StaffProfile
from app.modules.students.models import Student
from app.modules.tenancy.models import Role, RoleGrant, RolePermission


def _col(key: str, label: str, col_type: str = "text", *, groupable: bool = False, aggregatable: bool = False) -> s.ReportColumnMeta:
    return s.ReportColumnMeta(
        key=key,
        label=label,
        col_type=col_type,
        groupable=groupable,
        aggregatable=aggregatable,
    )


REPORT_REGISTRY: dict[str, dict[str, Any]] = {
    "students": {
        "category": "Students",
        "label": "Student Directory",
        "description": "Authorized student profiles and current enrolment status.",
        "permission": "students.read",
        "module": None,
        "model": Student,
        "default_columns": ["admission_no", "full_name", "current_status", "gender"],
        "columns": {
            "admission_no": _col("admission_no", "Admission Number"),
            "full_name": _col("full_name", "Student Name"),
            "current_status": _col("current_status", "Status", groupable=True),
            "gender": _col("gender", "Gender", groupable=True),
            "date_of_birth": _col("date_of_birth", "Date of Birth", "date"),
        },
    },
    "fee_invoices": {
        "category": "Fees & Finance",
        "label": "Fee Invoices & Challans",
        "description": "Issued challans with net billed, paid, and outstanding PKR totals.",
        "permission": "fees.collect",
        "module": "billing",
        "model": FeeInvoice,
        "default_columns": ["invoice_number", "period_key", "due_date", "net_amount_paisa", "paid_paisa", "outstanding_paisa", "status"],
        "columns": {
            "invoice_number": _col("invoice_number", "Challan Number"),
            "period_key": _col("period_key", "Fee Month", groupable=True),
            "due_date": _col("due_date", "Due Date", "date"),
            "subtotal_paisa": _col("subtotal_paisa", "Gross Amount (PKR)", "currency_paisa", aggregatable=True),
            "discount_paisa": _col("discount_paisa", "Discount (PKR)", "currency_paisa", aggregatable=True),
            "net_amount_paisa": _col("net_amount_paisa", "Net Amount (PKR)", "currency_paisa", aggregatable=True),
            "paid_paisa": _col("paid_paisa", "Paid Amount (PKR)", "currency_paisa", aggregatable=True),
            "outstanding_paisa": _col("outstanding_paisa", "Outstanding (PKR)", "currency_paisa", aggregatable=True),
            "status": _col("status", "Payment Status", groupable=True),
        },
    },
    "fee_payments": {
        "category": "Fees & Finance",
        "label": "Fee Collections & Receipts",
        "description": "Recorded fee payments and payment methods.",
        "permission": "fees.collect",
        "module": "billing",
        "model": FeePayment,
        "default_columns": ["receipt_number", "payment_date", "payment_method", "amount_paisa", "status"],
        "columns": {
            "receipt_number": _col("receipt_number", "Receipt Number"),
            "payment_date": _col("payment_date", "Payment Date", "date"),
            "payment_method": _col("payment_method", "Payment Method", groupable=True),
            "amount_paisa": _col("amount_paisa", "Amount (PKR)", "currency_paisa", aggregatable=True),
            "status": _col("status", "Status", groupable=True),
        },
    },
    "attendance": {
        "category": "Attendance",
        "label": "Student Attendance Records",
        "description": "Attendance entries across recorded school days.",
        "permission": "attendance.submit",
        "module": "attendance",
        "model": AttendanceMark,
        "default_columns": ["status", "recorded_at"],
        "columns": {
            "status": _col("status", "Attendance Status", groupable=True),
            "recorded_at": _col("recorded_at", "Recorded Date", "datetime"),
        },
    },
    "exam_results": {
        "category": "Academics",
        "label": "Published Examination Results",
        "description": "Immutable published result snapshots only.",
        "permission": "students.read",
        "module": "exams",
        "model": ResultSnapshot,
        "default_columns": ["snapshot_version", "percentage_text", "grade_label", "status"],
        "columns": {
            "snapshot_version": _col("snapshot_version", "Result Version", "number"),
            "percentage_text": _col("percentage_text", "Percentage"),
            "grade_label": _col("grade_label", "Grade", groupable=True),
            "status": _col("status", "Status", groupable=True),
        },
    },
    "staff": {
        "category": "Staff",
        "label": "Staff Directory",
        "description": "Active and historical staff profiles.",
        "permission": "staff.read",
        "module": None,
        "model": StaffProfile,
        "default_columns": ["full_name", "employee_code", "designation", "status"],
        "columns": {
            "full_name": _col("full_name", "Staff Name"),
            "employee_code": _col("employee_code", "Employee Code"),
            "designation": _col("designation", "Designation", groupable=True),
            "status": _col("status", "Status", groupable=True),
        },
    },
    "payroll_payslips": {
        "category": "Payroll",
        "label": "Payroll Payslips",
        "description": "Confidential salary figures (requires payroll.read).",
        "permission": "payroll.read",
        "module": None,
        "model": Payslip,
        "default_columns": ["base_salary_paisa", "allowances_paisa", "deductions_paisa", "net_pay_paisa"],
        "columns": {
            "base_salary_paisa": _col("base_salary_paisa", "Basic Salary (PKR)", "currency_paisa", aggregatable=True),
            "allowances_paisa": _col("allowances_paisa", "Allowances (PKR)", "currency_paisa", aggregatable=True),
            "deductions_paisa": _col("deductions_paisa", "Deductions (PKR)", "currency_paisa", aggregatable=True),
            "net_pay_paisa": _col("net_pay_paisa", "Net Pay (PKR)", "currency_paisa", aggregatable=True),
        },
    },
    "inventory_items": {
        "category": "Operations",
        "label": "Inventory Balances",
        "description": "Stock items, categories, units, and minimum thresholds.",
        "permission": "inventory.read",
        "module": None,
        "model": StockItem,
        "default_columns": ["item_code", "name", "category", "unit", "min_stock_level"],
        "columns": {
            "item_code": _col("item_code", "Item Code"),
            "name": _col("name", "Item Name"),
            "category": _col("category", "Category", groupable=True),
            "unit": _col("unit", "Unit", groupable=True),
            "min_stock_level": _col("min_stock_level", "Minimum Stock", "number"),
        },
    },
    "transport_routes": {
        "category": "Operations",
        "label": "Transport Routes",
        "description": "Transport routes, vehicles, drivers, and seating capacities.",
        "permission": "students.read",
        "module": "transport",
        "model": TransportRoute,
        "default_columns": ["route_name", "vehicle_number", "driver_name", "seating_capacity", "status"],
        "columns": {
            "route_name": _col("route_name", "Route Name"),
            "vehicle_number": _col("vehicle_number", "Vehicle Number"),
            "driver_name": _col("driver_name", "Driver Name"),
            "seating_capacity": _col("seating_capacity", "Capacity", "number", aggregatable=True),
            "status": _col("status", "Status", groupable=True),
        },
    },
    "form_responses": {
        "category": "Forms",
        "label": "Form Responses Summary",
        "description": "Submitted form response metadata.",
        "permission": "students.read",
        "module": None,
        "model": CustomFormSubmission,
        "default_columns": ["form_version", "respondent_type", "status", "submitted_at"],
        "columns": {
            "form_version": _col("form_version", "Form Version", "number"),
            "respondent_type": _col("respondent_type", "Respondent Type", groupable=True),
            "status": _col("status", "Status", groupable=True),
            "submitted_at": _col("submitted_at", "Submitted Date", "datetime"),
        },
    },
}


def _active_grants(actor: TenantContext):
    today = date.today()
    return (
        RoleGrant.school_id == actor.school_id,
        RoleGrant.membership_id == actor.membership_id,
        (RoleGrant.starts_on.is_(None)) | (RoleGrant.starts_on <= today),
        (RoleGrant.ends_on.is_(None)) | (RoleGrant.ends_on >= today),
    )


async def _report_campuses(db: AsyncSession, actor: TenantContext, permission: str):
    # A section or subject grant never authorizes a whole-campus aggregate.
    return (await db.scalars(
        select(RoleGrant.campus_id)
        .join(RolePermission, RolePermission.role_id == RoleGrant.role_id)
        .where(
            *_active_grants(actor),
            RoleGrant.campus_id.is_not(None),
            RoleGrant.section_id.is_(None),
            RoleGrant.subject_id.is_(None),
            RolePermission.school_id == actor.school_id,
            RolePermission.permission_key == permission,
        )
    )).all()


async def list_authorized_datasets(
    db: AsyncSession, actor: TenantContext
) -> list[s.ReportDatasetMeta]:
    ent = await get_school_entitlements(db, actor.school_id)
    out: list[s.ReportDatasetMeta] = []
    for key, spec in REPORT_REGISTRY.items():
        if spec["module"] and spec["module"] not in ent.enabled_modules:
            continue
        if not await has_permission(db, actor, spec["permission"]):
            continue
        model = spec["model"]
        if not await has_permission(
            db, actor, spec["permission"], require_school_wide=True
        ):
            if not hasattr(model, "campus_id") or not await _report_campuses(db, actor, spec["permission"]):
                continue
        out.append(
            s.ReportDatasetMeta(
                key=key,
                category=spec["category"],
                label=spec["label"],
                description=spec["description"],
                required_permission=spec["permission"],
                module_key=spec["module"],
                columns=list(spec["columns"].values()),
                default_columns=list(spec["default_columns"]),
            )
        )
    return out


def _extract_value(rec: Any, dataset: str, col_key: str) -> Any:
    if dataset == "fee_invoices" and col_key == "outstanding_paisa":
        if getattr(rec, "status", "") in ("void", "cancelled"):
            return 0
        return max(0, int(getattr(rec, "net_amount_paisa", 0) or 0) - int(getattr(rec, "paid_paisa", 0) or 0))
    val = getattr(rec, col_key, None)
    if hasattr(val, "isoformat"):
        return val.isoformat()
    return val


def _apply_filters(records: list[Any], dataset: str, filters: list[s.ReportFilter]) -> list[Any]:
    if not filters:
        return records
    out: list[Any] = []
    for rec in records:
        ok = True
        for flt in filters:
            val = _extract_value(rec, dataset, flt.field)
            target = flt.value
            if flt.op == "is_empty":
                ok = val is None or val == ""
            elif flt.op == "is_not_empty":
                ok = val is not None and val != ""
            elif flt.op == "eq":
                ok = str(val) == str(target)
            elif flt.op == "neq":
                ok = str(val) != str(target)
            elif flt.op == "contains":
                ok = target is not None and str(target).lower() in str(val or "").lower()
            elif flt.op == "gt":
                try:
                    ok = val is not None and float(val) > float(target)
                except (ValueError, TypeError):
                    ok = str(val or "") > str(target or "")
            elif flt.op == "lt":
                try:
                    ok = val is not None and float(val) < float(target)
                except (ValueError, TypeError):
                    ok = str(val or "") < str(target or "")
            if not ok:
                break
        if ok:
            out.append(rec)
    return out


async def run_safe_custom_report(
    db: AsyncSession, actor: TenantContext, body: s.SafeReportRequest, *, export_all: bool = False
) -> s.SafeReportOut:
    spec = REPORT_REGISTRY.get(body.dataset)
    if spec is None:
        raise HTTPException(404, detail=f"Unknown report dataset: {body.dataset}")

    ent = await get_school_entitlements(db, actor.school_id)
    if spec["module"] and spec["module"] not in ent.enabled_modules:
        raise HTTPException(403, detail=f"Module '{spec['module']}' is not available on your current plan")

    req_perm = spec["permission"]
    if not await has_permission(db, actor, req_perm):
        raise HTTPException(403, detail=f"Permission denied: {req_perm}")

    allowed_cols: dict[str, s.ReportColumnMeta] = spec["columns"]
    disallowed = [c for c in body.columns if c not in allowed_cols]
    if disallowed:
        raise HTTPException(
            403,
            detail=f"Restricted or unknown report columns rejected: {', '.join(disallowed)}",
        )
    for flt in body.filters:
        if flt.field not in allowed_cols:
            raise HTTPException(403, detail=f"Invalid filter column: {flt.field}")

    model = spec["model"]
    stmt = select(model).where(model.school_id == actor.school_id)
    if body.dataset == "exam_results":
        stmt = stmt.where(ResultSnapshot.status == "published")

    # Strict campus scope enforcement: fail closed when dataset lacks campus_id
    is_school_wide = await has_permission(db, actor, req_perm, require_school_wide=True)
    if not is_school_wide:
        if not hasattr(model, "campus_id"):
            raise HTTPException(
                403,
                detail="School-wide permission is required for this report dataset.",
            )
        campus_ids = await _report_campuses(db, actor, req_perm)
        if not campus_ids:
            raise HTTPException(403, detail="No authorized campus scope found for this report.")
        stmt = stmt.where(model.campus_id.in_(campus_ids))

    # Stable server-side ordering
    if body.sort_by and body.sort_by in allowed_cols and hasattr(model, body.sort_by):
        col_attr = getattr(model, body.sort_by)
        stmt = stmt.order_by(asc(col_attr) if body.sort_dir == "asc" else desc(col_attr))
    elif hasattr(model, "created_at"):
        stmt = stmt.order_by(desc(model.created_at))

    # Fast database-level pagination & totals using subquery columns (prevents CROSS JOIN multiplication)
    totals: dict[str, Any] = {}
    groups: list[dict[str, Any]] = []
    if not body.filters and not body.group_by and not export_all:
        subq = stmt.order_by(None).subquery()
        total_count = int(await db.scalar(select(func.count()).select_from(subq)) or 0)
        start = max(0, (body.page - 1) * body.page_size)
        page_records = list(await db.scalars(stmt.offset(start).limit(body.page_size)))
        for col_key in body.columns:
            meta = allowed_cols[col_key]
            if not meta.aggregatable:
                continue
            if body.dataset == "fee_invoices" and col_key == "outstanding_paisa":
                all_sub = (
                    select(
                        func.coalesce(
                            func.sum(subq.c.net_amount_paisa - subq.c.paid_paisa), 0
                        )
                    )
                    .select_from(subq)
                    .where(subq.c.status.notin_(["void", "cancelled"]))
                )
                totals[col_key] = max(0, int(await db.scalar(all_sub) or 0))
            elif col_key in subq.c:
                totals[col_key] = int(
                    await db.scalar(
                        select(func.coalesce(func.sum(subq.c[col_key]), 0)).select_from(subq)
                    )
                    or 0
                )
    else:
        all_records = list(await db.scalars(stmt))
        filtered = _apply_filters(all_records, body.dataset, body.filters)
        total_count = len(filtered)
        if export_all and total_count > 10000:
            raise HTTPException(
                413,
                detail="Export exceeds the 10,000-row limit. Please narrow your filters and try again.",
            )
        for col_key in body.columns:
            meta = allowed_cols[col_key]
            if meta.aggregatable:
                vals = [_extract_value(r, body.dataset, col_key) for r in filtered]
                nums = [int(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
                totals[col_key] = sum(nums)
        if body.group_by and body.group_by in allowed_cols:
            counts: dict[str, int] = {}
            for r in filtered:
                gval = str(_extract_value(r, body.dataset, body.group_by) or "Unspecified")
                counts[gval] = counts.get(gval, 0) + 1
            groups = [{"group": k, "count": v} for k, v in sorted(counts.items(), key=lambda x: x[1], reverse=True)]
        if export_all:
            page_records = filtered
        else:
            start = max(0, (body.page - 1) * body.page_size)
            page_records = filtered[start : start + body.page_size]

    rows = [
        {col_key: _extract_value(r, body.dataset, col_key) for col_key in body.columns}
        for r in page_records
    ]
    return s.SafeReportOut(
        dataset=body.dataset,
        label=spec["label"],
        columns=body.columns,
        column_labels={k: allowed_cols[k].label for k in body.columns},
        column_types={k: allowed_cols[k].col_type for k in body.columns},
        rows=rows,
        total_count=total_count,
        page=1 if export_all else body.page,
        page_size=len(page_records) if export_all else body.page_size,
        totals=totals,
        groups=groups,
        generated_at=datetime.now(timezone.utc),
    )


async def create_saved_report(
    db: AsyncSession, actor: TenantContext, body: s.SavedReportCreate
) -> SavedReportDefinition:
    spec = REPORT_REGISTRY.get(body.dataset)
    if spec is None:
        raise HTTPException(404, detail=f"Unknown dataset: {body.dataset}")
    if not await has_permission(db, actor, spec["permission"]):
        raise HTTPException(403, detail=f"Permission denied: {spec['permission']}")
    row = SavedReportDefinition(
        school_id=actor.school_id,
        name=body.name.strip(),
        description=body.description.strip() if body.description else None,
        category=body.category,
        dataset=body.dataset,
        columns_json=body.columns,
        filters_json=[f.model_dump() for f in body.filters],
        sort_json={"sort_by": body.sort_by, "sort_dir": body.sort_dir},
        group_by=body.group_by,
        visibility=body.visibility,
        shared_user_ids=body.shared_user_ids,
        shared_role_codes=body.shared_role_codes,
        created_by_user_id=actor.user_id,
    )
    db.add(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="report.saved",
        target_type="saved_report",
        target_id=str(row.id),
        metadata={"dataset": row.dataset, "visibility": row.visibility},
    )
    return row


async def list_saved_reports(db: AsyncSession, actor: TenantContext) -> list[SavedReportDefinition]:
    role_codes = list(
        await db.scalars(
            select(Role.code)
            .join(RoleGrant, RoleGrant.role_id == Role.id)
            .where(
                *_active_grants(actor),
                Role.school_id == actor.school_id,
            )
        )
    )
    rows = list(
        await db.scalars(
            select(SavedReportDefinition)
            .where(
                SavedReportDefinition.school_id == actor.school_id,
                or_(
                    SavedReportDefinition.created_by_user_id == actor.user_id,
                    SavedReportDefinition.visibility == "roles",
                    SavedReportDefinition.visibility == "users",
                ),
            )
            .order_by(SavedReportDefinition.updated_at.desc())
        )
    )
    visible: list[SavedReportDefinition] = []
    for r in rows:
        if r.created_by_user_id == actor.user_id:
            visible.append(r)
        elif r.visibility == "users" and str(actor.user_id) in (r.shared_user_ids or []):
            visible.append(r)
        elif r.visibility == "roles" and any(rc in (r.shared_role_codes or []) for rc in role_codes):
            visible.append(r)
    return visible


async def delete_saved_report(db: AsyncSession, actor: TenantContext, report_id: uuid.UUID) -> None:
    row = await db.scalar(
        select(SavedReportDefinition).where(
            SavedReportDefinition.school_id == actor.school_id,
            SavedReportDefinition.id == report_id,
        )
    )
    if row is None:
        raise HTTPException(404, detail="Saved report not found")
    if row.created_by_user_id != actor.user_id and not await has_permission(db, actor, "setup.manage"):
        raise HTTPException(403, detail="Only the creator or school owner can delete this saved report")
    await db.delete(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="report.deleted",
        target_type="saved_report",
        target_id=str(report_id),
    )
