import uuid

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import has_permission
from app.core.tenancy import TenantContext
from app.modules.exams.models import ResultSnapshot
from app.modules.finance.models import FeeInvoice
from app.modules.forms import schemas as s
from app.modules.forms.models import CustomFormDefinition, CustomFormSubmission
from app.modules.students.models import Student

ALLOWED_REPORT_COLUMNS: dict[str, tuple[str, set[str]]] = {
    "students": ("students.read", {"admission_no", "full_name", "status", "gender"}),
    "fee_invoices": (
        "fees.collect",
        {"invoice_number", "period_key", "due_date", "net_amount_paisa", "paid_paisa", "status"},
    ),
    "exam_results": ("students.read", {"snapshot_version", "percentage_text", "grade_label", "status"}),
}


async def create_form_version(
    db: AsyncSession, actor: TenantContext, body: s.CustomFormCreate
) -> CustomFormDefinition:
    sid = actor.school_id
    max_ver = await db.scalar(
        select(func.coalesce(func.max(CustomFormDefinition.version), 0)).where(
            CustomFormDefinition.school_id == sid,
            CustomFormDefinition.form_key == body.form_key,
        )
    )
    active = list(
        await db.scalars(
            select(CustomFormDefinition).where(
                CustomFormDefinition.school_id == sid,
                CustomFormDefinition.form_key == body.form_key,
                CustomFormDefinition.is_active.is_(True),
            )
        )
    )
    for row in active:
        row.is_active = False

    form = CustomFormDefinition(
        school_id=sid,
        form_key=body.form_key,
        title=body.title,
        version=(max_ver or 0) + 1,
        fields_json=[f.model_dump() for f in body.fields],
        is_active=True,
        created_by_user_id=actor.user_id,
    )
    db.add(form)
    await db.flush()
    return form


async def list_forms(db: AsyncSession, school_id: uuid.UUID) -> list[CustomFormDefinition]:
    return list(
        await db.scalars(
            select(CustomFormDefinition)
            .where(CustomFormDefinition.school_id == school_id)
            .order_by(CustomFormDefinition.form_key.asc(), CustomFormDefinition.version.desc())
        )
    )


async def submit_form(
    db: AsyncSession, actor: TenantContext, form_id: uuid.UUID, body: s.FormSubmitRequest
) -> CustomFormSubmission:
    form = await db.scalar(
        select(CustomFormDefinition).where(
            CustomFormDefinition.school_id == actor.school_id, CustomFormDefinition.id == form_id
        )
    )
    if form is None:
        raise HTTPException(status_code=404, detail="Form definition not found")
    for field in form.fields_json:
        if field.get("required") and field["key"] not in body.answers:
            raise HTTPException(
                status_code=422, detail=f"Missing required field '{field['key']}'"
            )
    sub = CustomFormSubmission(
        school_id=actor.school_id,
        form_definition_id=form.id,
        form_version=form.version,
        subject_id=body.subject_id,
        answers_json=body.answers,
        submitted_by_user_id=actor.user_id,
    )
    db.add(sub)
    await db.flush()
    return sub


async def list_submissions(
    db: AsyncSession, school_id: uuid.UUID, form_key: str | None = None
) -> list[CustomFormSubmission]:
    stmt = select(CustomFormSubmission).where(CustomFormSubmission.school_id == school_id)
    if form_key:
        def_ids = list(
            await db.scalars(
                select(CustomFormDefinition.id).where(
                    CustomFormDefinition.school_id == school_id,
                    CustomFormDefinition.form_key == form_key,
                )
            )
        )
        stmt = stmt.where(CustomFormSubmission.form_definition_id.in_(def_ids) if def_ids else False)
    return list(await db.scalars(stmt.order_by(CustomFormSubmission.submitted_at.desc())))


async def run_safe_custom_report(
    db: AsyncSession, actor: TenantContext, body: s.SafeReportRequest
) -> s.SafeReportOut:
    req_perm, allowed_cols = ALLOWED_REPORT_COLUMNS[body.dataset]
    if not await has_permission(db, actor, req_perm):
        raise HTTPException(status_code=403, detail=f"Permission denied: {req_perm}")
    disallowed = [c for c in body.columns if c not in allowed_cols]
    if disallowed:
        raise HTTPException(
            status_code=403,
            detail=f"Restricted or unknown report columns rejected: {', '.join(disallowed)}",
        )

    if body.dataset == "students":
        records = list(
            await db.scalars(select(Student).where(Student.school_id == actor.school_id).limit(200))
        )
    elif body.dataset == "fee_invoices":
        records = list(
            await db.scalars(select(FeeInvoice).where(FeeInvoice.school_id == actor.school_id).limit(200))
        )
    else:
        records = list(
            await db.scalars(
                select(ResultSnapshot)
                .where(ResultSnapshot.school_id == actor.school_id, ResultSnapshot.status == "published")
                .limit(200)
            )
        )

    rows = []
    for rec in records:
        row_dict = {}
        for col in body.columns:
            val = getattr(rec, col, None)
            row_dict[col] = val.isoformat() if hasattr(val, "isoformat") else val
        rows.append(row_dict)
    return s.SafeReportOut(dataset=body.dataset, columns=body.columns, rows=rows)
