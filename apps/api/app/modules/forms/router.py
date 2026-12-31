import base64
import binascii
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.files.models import StoredFile
from app.modules.files.scanner import quarantine_and_scan_file
from app.modules.forms import exports, portal_service, reports_service, service
from app.modules.forms import schemas as s
from app.modules.forms.templates import FORM_TEMPLATES, REPORT_TEMPLATES
from app.modules.tenancy.models import School

router = APIRouter(prefix="/schools/{school_id}/forms", tags=["forms-and-reports"])


async def _require_any(db: AsyncSession, actor: TenantContext, *perms: str) -> None:
    for p in perms:
        if await has_permission(db, actor, p):
            return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Permission denied: requires one of {', '.join(perms)}",
    )


def _format_totals_row(report: s.SafeReportOut) -> list[str] | None:
    if not report.totals:
        return None
    row: list[str] = []
    for idx, col in enumerate(report.columns):
        if col in report.totals:
            ctype = report.column_types.get(col, "text")
            row.append(exports.format_value(report.totals[col], ctype))
        elif idx == 0:
            row.append(f"TOTAL ({report.total_count} rows)")
        else:
            row.append("")
    return row


# =====================================================================
# Forms Dashboard, Templates & Management (Phase 1 & 2)
# =====================================================================


@router.get("/templates")
async def get_form_templates(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.manage", "setup.manage", "forms.read", "students.read")
    return FORM_TEMPLATES


@router.get("/dashboard", response_model=s.FormDashboardSummary)
async def get_forms_dashboard(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.read", "forms.manage", "setup.manage", "students.read")
    return await service.get_forms_dashboard_summary(db, actor.school_id)


@router.post("/definitions", response_model=s.CustomFormOut)
async def create_form_version(
    body: s.CustomFormCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.manage", "setup.manage")
    form = await service.create_form_version(db, actor, body)
    if form.status in ("published", "scheduled"):
        await portal_service.send_form_publication_notice(db, actor.school_id, form)
    out = await service._enrich_form_out(db, form, response_count=0)
    await db.commit()
    return out


@router.patch("/definitions/{form_id}", response_model=s.CustomFormOut)
async def update_draft_form(
    form_id: uuid.UUID,
    body: s.CustomFormDraftUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.manage", "setup.manage")
    form = await service.update_draft_form(db, actor, form_id, body)
    out = await service._enrich_form_out(db, form)
    await db.commit()
    return out


@router.post("/definitions/{form_id}/publish", response_model=s.CustomFormOut)
async def publish_form(
    form_id: uuid.UUID,
    body: s.FormPublishRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.publish", "forms.manage", "setup.manage")
    form = await service.set_form_status(db, actor, form_id, "publish", body)
    await portal_service.send_form_publication_notice(db, actor.school_id, form)
    out = await service._enrich_form_out(db, form)
    await db.commit()
    return out


@router.post("/definitions/{form_id}/close", response_model=s.CustomFormOut)
async def close_form(
    form_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.publish", "forms.manage", "setup.manage")
    form = await service.set_form_status(db, actor, form_id, "close")
    out = await service._enrich_form_out(db, form)
    await db.commit()
    return out


@router.post("/definitions/{form_id}/reopen", response_model=s.CustomFormOut)
async def reopen_form(
    form_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.publish", "forms.manage", "setup.manage")
    form = await service.set_form_status(db, actor, form_id, "reopen")
    out = await service._enrich_form_out(db, form)
    await db.commit()
    return out


@router.post("/definitions/{form_id}/archive", response_model=s.CustomFormOut)
async def archive_form(
    form_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.manage", "setup.manage")
    form = await service.set_form_status(db, actor, form_id, "archive")
    out = await service._enrich_form_out(db, form)
    await db.commit()
    return out


@router.post("/definitions/{form_id}/duplicate", response_model=s.CustomFormOut)
async def duplicate_form(
    form_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.manage", "setup.manage")
    form = await service.duplicate_form(db, actor, form_id)
    out = await service._enrich_form_out(db, form, response_count=0)
    await db.commit()
    return out


@router.delete("/definitions/{form_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_form(
    form_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.manage", "setup.manage")
    await service.delete_unused_form(db, actor, form_id)
    await db.commit()


@router.get("/definitions", response_model=list[s.CustomFormOut])
async def list_forms(
    status_filter: str | None = Query(default=None, alias="status"),
    category: str | None = Query(default=None),
    audience: str | None = Query(default=None),
    q: str | None = Query(default=None),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    if actor.context_type != "guardian":
        await _require_any(db, actor, "forms.read", "forms.manage", "setup.manage", "students.read")
    forms = await service.list_forms(
        db, actor.school_id, status_filter=status_filter, category=category, audience=audience, q=q
    )
    if not (await has_permission(db, actor, "forms.manage") or await has_permission(db, actor, "setup.manage")):
        forms = [
            f.model_copy(update={"audience_config": {}})
            for f in forms if f.status == "published" and await service.eligible(db, actor, f, listing=True)
        ]
    return forms


# =====================================================================
# Submissions & Response Analytics (Phase 2)
# =====================================================================


# =====================================================================
# Parent & Staff Portal Forms + Reminders (Phases 1–4)
# =====================================================================


@router.get("/my-forms", response_model=list[s.MyAssignedFormOut])
async def list_my_forms(
    student_id: uuid.UUID | None = Query(default=None),
    status_filter: str = Query(default="all", alias="status"),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await portal_service.list_my_assigned_forms(
        db, actor, student_id=student_id, status_filter=status_filter
    )


@router.get("/my-submissions", response_model=list[s.FormSubmissionOut])
async def list_my_submissions(
    student_id: uuid.UUID | None = Query(default=None),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await portal_service.list_my_submissions(db, actor, student_id=student_id)


@router.get("/definitions/{form_id}/audience-preview", response_model=s.FormAudiencePreviewOut)
async def get_form_audience_preview(
    form_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.responses.read", "forms.manage", "setup.manage")
    form = await db.scalar(
        select(service.CustomFormDefinition).where(
            service.CustomFormDefinition.school_id == actor.school_id,
            service.CustomFormDefinition.id == form_id,
        )
    )
    if form is None:
        raise HTTPException(404, detail="Form not found")
    return await portal_service.get_audience_preview(db, actor.school_id, form)


@router.get("/definitions/{form_id}/pending-recipients", response_model=list[s.FormPendingRecipientOut])
async def get_form_pending_recipients(
    form_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.responses.read", "forms.manage", "setup.manage")
    return await portal_service.get_pending_recipients(db, actor, form_id)


@router.post("/definitions/{form_id}/remind", response_model=s.FormReminderResultOut)
async def send_form_reminder(
    form_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.publish", "forms.manage", "setup.manage")
    res = await portal_service.send_form_reminders(db, actor, form_id)
    await db.commit()
    return res


@router.post("/definitions/{form_id}/attachments", response_model=s.FormAttachmentUploadOut, status_code=status.HTTP_201_CREATED)
async def upload_form_attachment(
    form_id: uuid.UUID,
    body: s.FormAttachmentUploadRequest,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    """Upload and validate a file attachment strictly for an eligible form respondent."""
    db, actor = tenant_db
    form = await db.scalar(
        select(service.CustomFormDefinition).where(
            service.CustomFormDefinition.school_id == actor.school_id,
            service.CustomFormDefinition.id == form_id,
        )
    )
    if form is None:
        raise HTTPException(404, detail="Form not found")
    if not await service.eligible(db, actor, form, subject_id=body.student_id):
        raise HTTPException(403, detail="You are not authorized to upload attachments for this form.")
    has_file_field = any(
        f.get("field_type") == "file" for f in (form.fields_json or [])
    )
    if not has_file_field:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This form does not contain a file attachment question.",
        )
    now = datetime.now(timezone.utc)
    if form.status != "published" or not form.is_active:
        raise HTTPException(409, detail="This form is not currently accepting attachments.")
    if form.opens_at is not None and now < form.opens_at:
        raise HTTPException(409, detail="This form is not open for submissions yet.")
    if form.closes_at is not None and now > form.closes_at:
        raise HTTPException(409, detail="This form's closing date has passed.")

    try:
        raw_bytes = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid file data")

    settings = request.app.state.settings
    outcome = quarantine_and_scan_file(
        storage_root=settings.local_storage_root,
        school_id=actor.school_id,
        filename=body.filename,
        declared_content_type=body.content_type.strip().lower(),
        raw_bytes=raw_bytes,
        max_bytes=settings.max_upload_bytes,
        malware_scanner_backend=settings.malware_scanner_backend,
        malware_scan_required=settings.malware_scan_required,
        clamd_host=settings.clamd_host,
        clamd_port=settings.clamd_port,
    )
    if outcome.scan_status == "quarantined":
        raise HTTPException(
            status_code=503,
            detail=outcome.rejection_reason or "File held in quarantine because mandatory antivirus scanning is unavailable.",
        )
    if outcome.scan_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=outcome.rejection_reason or "File type or content is not permitted.",
        )

    rec = StoredFile(
        school_id=actor.school_id,
        uploaded_by_user_id=actor.user_id,
        original_filename=outcome.original_filename,
        display_name=outcome.original_filename,
        storage_key=outcome.storage_key,
        declared_content_type=body.content_type.strip().lower(),
        detected_content_type=outcome.detected_content_type,
        size_bytes=outcome.size_bytes,
        sha256_hex=outcome.sha256_hex,
        category="form_attachments",
        classification="confidential",
        source_module="forms",
        scan_status="approved",
        malware_scan_status=outcome.malware_scan_status,
        malware_scan_engine=outcome.malware_scan_engine,
        malware_scanned_at=outcome.malware_scanned_at,
        reviewed_at=datetime.now(timezone.utc),
    )
    db.add(rec)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="form.attachment_uploaded",
        target_type="stored_file",
        target_id=str(rec.id),
        metadata={
            "form_id": str(form.id),
            "student_id": str(body.student_id) if body.student_id else None,
            "filename": outcome.original_filename,
        },
    )
    await db.commit()
    return s.FormAttachmentUploadOut(
        file_id=rec.id,
        filename=rec.original_filename,
        size_bytes=rec.size_bytes,
        scan_status=rec.scan_status,
        reference=f"stored-file:{rec.id}:{rec.original_filename}",
    )


@router.post("/definitions/{form_id}/submit", response_model=s.FormSubmissionOut)
async def submit_form(
    form_id: uuid.UUID,
    body: s.FormSubmitRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    row = await service.submit_form(db, actor, form_id, body, idempotency_key=idempotency_key)
    await db.commit()
    return s.FormSubmissionOut(
        id=row.id,
        form_definition_id=row.form_definition_id,
        form_version=row.form_version,
        subject_id=row.subject_id,
        campus_id=row.campus_id,
        respondent_type=row.respondent_type,
        status=row.status,
        answers_json=row.answers_json,
        submitted_at=row.submitted_at,
        updated_at=row.updated_at,
    )


@router.patch("/submissions/{submission_id}", response_model=s.FormSubmissionOut)
async def edit_submission(
    submission_id: uuid.UUID,
    body: s.FormSubmissionEditRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    row = await service.edit_submission(db, actor, submission_id, body)
    await db.commit()
    return s.FormSubmissionOut(
        id=row.id,
        form_definition_id=row.form_definition_id,
        form_version=row.form_version,
        subject_id=row.subject_id,
        campus_id=row.campus_id,
        respondent_type=row.respondent_type,
        status=row.status,
        answers_json=row.answers_json,
        submitted_at=row.submitted_at,
        updated_at=row.updated_at,
    )


@router.get("/submissions", response_model=list[s.FormSubmissionOut])
async def list_submissions(
    form_id: uuid.UUID | None = Query(default=None),
    form_key: str | None = Query(default=None),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.responses.read", "forms.manage", "setup.manage")
    return await service.list_submissions(db, actor.school_id, actor=actor, form_id=form_id, form_key=form_key)


@router.get("/definitions/{form_id}/analytics", response_model=s.FormAnalyticsOut)
async def get_form_analytics(
    form_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "forms.responses.read", "forms.manage", "setup.manage")
    return await service.get_form_analytics(db, actor, form_id)


# =====================================================================
# Advanced Report Builder, Saved Reports & Exports (Phases 3 & 4)
# =====================================================================


@router.get("/reports/datasets", response_model=list[s.ReportDatasetMeta])
async def list_report_datasets(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "reports.read", "records.export", "setup.manage", "students.read", "fees.collect", "staff.read")
    return await reports_service.list_authorized_datasets(db, actor)


@router.get("/reports/templates")
async def list_report_templates(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    datasets = await reports_service.list_authorized_datasets(db, actor)
    allowed_keys = {d.key for d in datasets}
    return [t for t in REPORT_TEMPLATES if t["dataset"] in allowed_keys]


@router.post("/reports/run", response_model=s.SafeReportOut)
async def run_safe_report(
    body: s.SafeReportRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "reports.read", "records.export", "setup.manage", "students.read", "fees.collect", "staff.read", "payroll.read")
    return await reports_service.run_safe_custom_report(db, actor, body)


@router.post("/reports/export/{fmt}")
async def export_custom_report(
    fmt: str,
    body: s.SafeReportRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    if fmt not in ("csv", "xlsx", "pdf"):
        raise HTTPException(422, detail="Format must be csv, xlsx, or pdf")
    await _require_any(db, actor, "reports.export", "records.export", "setup.manage")
    report = await reports_service.run_safe_custom_report(db, actor, body, export_all=True)

    headers = [report.column_labels.get(c, c) for c in report.columns]
    col_types = [report.column_types.get(c, "text") for c in report.columns]
    matrix = [[r.get(c) for c in report.columns] for r in report.rows]
    totals_row = _format_totals_row(report)

    school_name = "TaleemOS School"
    if fmt == "pdf":
        school = await db.scalar(select(School).where(School.id == actor.school_id))
        school_name = school.name if school else "TaleemOS School"

    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="report.exported",
        target_type="custom_report",
        target_id=report.dataset,
        metadata={"format": fmt, "row_count": len(matrix)},
    )
    await db.commit()

    if fmt == "csv":
        data = exports.build_csv_bytes(headers, col_types, matrix, totals_row)
        return Response(
            content=data,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{report.dataset}-report.csv"'},
        )
    if fmt == "xlsx":
        data = exports.build_xlsx_bytes(report.label, headers, col_types, matrix, totals_row)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{report.dataset}-report.xlsx"'},
        )
    data = exports.build_pdf_bytes(
        school_name=school_name,
        title=report.label,
        headers=headers,
        col_types=col_types,
        rows=matrix,
        totals_row=totals_row,
    )
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{report.dataset}-report.pdf"'},
    )


@router.get("/reports/saved", response_model=list[s.SavedReportOut])
async def list_saved_reports(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "reports.read", "reports.create", "records.export", "setup.manage")
    return await reports_service.list_saved_reports(db, actor)


@router.post("/reports/saved", response_model=s.SavedReportOut, status_code=status.HTTP_201_CREATED)
async def create_saved_report(
    body: s.SavedReportCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await _require_any(db, actor, "reports.create", "records.export", "setup.manage")
    row = await reports_service.create_saved_report(db, actor, body)
    await db.commit()
    return row


@router.delete("/reports/saved/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_saved_report(
    report_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    await reports_service.delete_saved_report(db, actor, report_id)
    await db.commit()
