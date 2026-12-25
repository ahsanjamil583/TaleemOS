import uuid
from datetime import date

from fastapi import HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.documents import schemas as s
from app.modules.documents.models import BulkDocumentBatch, IssuedDocument, PrintTemplate
from app.modules.finance.service import _build_simple_pdf
from app.modules.setup.models import ClassLevel, Section
from app.modules.staff.models import StaffProfile
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import School

EXIT_STUDENT_STATUSES = frozenset({"withdrawn", "transferred", "graduated", "left"})


async def create_print_template(
    db: AsyncSession, actor: TenantContext, body: s.PrintTemplateCreate
) -> PrintTemplate:
    sid = actor.school_id
    max_ver = await db.scalar(
        select(func.coalesce(func.max(PrintTemplate.version), 0)).where(
            PrintTemplate.school_id == sid,
            PrintTemplate.doc_type == body.doc_type,
        )
    )
    existing_active = list(
        await db.scalars(
            select(PrintTemplate).where(
                PrintTemplate.school_id == sid,
                PrintTemplate.doc_type == body.doc_type,
                PrintTemplate.is_active.is_(True),
            )
        )
    )
    for row in existing_active:
        row.is_active = False

    tmpl = PrintTemplate(
        school_id=sid,
        doc_type=body.doc_type,
        name=body.name,
        version=(max_ver or 0) + 1,
        logo_url=body.logo_url,
        header_text=body.header_text,
        body_wording=body.body_wording,
        fields_json=body.fields_json,
        signature_label=body.signature_label,
        authorized_signer_name=body.authorized_signer_name,
        is_active=True,
        created_by_user_id=actor.user_id,
    )
    db.add(tmpl)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="documents.template.created",
        target_type="print_template",
        target_id=str(tmpl.id),
        revision=tmpl.version,
        metadata={"doc_type": body.doc_type},
    )
    return tmpl


async def list_print_templates(
    db: AsyncSession, school_id: uuid.UUID, doc_type: str | None = None
) -> list[PrintTemplate]:
    stmt = select(PrintTemplate).where(PrintTemplate.school_id == school_id)
    if doc_type:
        stmt = stmt.where(PrintTemplate.doc_type == doc_type)
    rows = await db.scalars(stmt.order_by(PrintTemplate.doc_type.asc(), PrintTemplate.version.desc()))
    return list(rows)


async def get_active_template(
    db: AsyncSession, school_id: uuid.UUID, doc_type: str
) -> PrintTemplate | None:
    return await db.scalar(
        select(PrintTemplate)
        .where(
            PrintTemplate.school_id == school_id,
            PrintTemplate.doc_type == doc_type,
            PrintTemplate.is_active.is_(True),
        )
        .order_by(PrintTemplate.version.desc())
        .limit(1)
    )


async def _resolve_template_snapshot(
    db: AsyncSession, school_id: uuid.UUID, doc_type: str
) -> tuple[uuid.UUID | None, int, str | None, str, str, str]:
    tmpl = await get_active_template(db, school_id, doc_type)
    school = await db.scalar(select(School).where(School.id == school_id))
    school_name = school.name if school else "TaleemOS School"
    if tmpl:
        sig = (
            f"{tmpl.authorized_signer_name} ({tmpl.signature_label})"
            if tmpl.authorized_signer_name
            else tmpl.signature_label
        )
        return tmpl.id, tmpl.version, tmpl.logo_url, tmpl.header_text, sig, tmpl.body_wording
    return None, 1, None, school_name, "Principal", ""


async def issue_id_card_batch(
    db: AsyncSession, actor: TenantContext, body: s.IdCardBatchRequest
) -> list[IssuedDocument]:
    sid = actor.school_id
    tmpl_id, tmpl_ver, logo_url, header, sig, wording = await _resolve_template_snapshot(
        db, sid, "id_card"
    )
    issued: list[IssuedDocument] = []

    if body.subject_type == "student":
        stmt = (
            select(Student, Enrolment, Section, ClassLevel)
            .join(
                Enrolment,
                and_(
                    Enrolment.school_id == Student.school_id,
                    Enrolment.student_id == Student.id,
                    Enrolment.status == "active",
                ),
            )
            .join(Section, and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id))
            .join(
                ClassLevel,
                and_(ClassLevel.school_id == Section.school_id, ClassLevel.id == Section.class_level_id),
            )
            .where(Student.school_id == sid, Student.status == "active")
        )
        if body.section_id:
            stmt = stmt.where(Enrolment.section_id == body.section_id)
        if body.subject_ids:
            stmt = stmt.where(Student.id.in_(body.subject_ids))
        rows = (await db.execute(stmt.order_by(Enrolment.roll_no.asc(), Student.full_name.asc()))).all()
        for student, enr, sec, cls in rows:
            doc_num = f"IDC-{date.today().strftime('%Y%m%d')}-{str(student.id)[:8].upper()}-{uuid.uuid4().hex[:4].upper()}"
            lines = [
                f"Header: {header}",
                f"Logo: {logo_url or 'Default School Crest'}",
                f"Card No: {doc_num}",
                f"Student: {student.full_name}",
                f"Admission No: {student.admission_no}",
                f"Class / Section: {cls.name} - {sec.name} (Roll {enr.roll_no})",
                f"Authorized Signature: {sig}",
            ]
            if wording:
                lines.append(wording)
            pdf = _build_simple_pdf(f"{header} - Student ID Card", lines)
            doc = IssuedDocument(
                school_id=sid,
                template_id=tmpl_id,
                template_version=tmpl_ver,
                doc_type="id_card",
                document_number=doc_num,
                subject_type="student",
                subject_id=student.id,
                subject_name=student.full_name,
                logo_snapshot_url=logo_url,
                header_snapshot=header,
                signature_snapshot=sig,
                metadata_json={"admission_no": student.admission_no, "section": sec.name},
                pdf_bytes=pdf,
                status="issued",
                issued_by_user_id=actor.user_id,
            )
            db.add(doc)
            issued.append(doc)
    else:
        stmt = select(StaffProfile).where(StaffProfile.school_id == sid, StaffProfile.status == "active")
        if body.subject_ids:
            stmt = stmt.where(StaffProfile.id.in_(body.subject_ids))
        staff_rows = list(await db.scalars(stmt.order_by(StaffProfile.full_name.asc())))
        for staff in staff_rows:
            doc_num = f"EMP-{date.today().strftime('%Y%m%d')}-{str(staff.id)[:8].upper()}-{uuid.uuid4().hex[:4].upper()}"
            lines = [
                f"Header: {header}",
                f"Logo: {logo_url or 'Default School Crest'}",
                f"Card No: {doc_num}",
                f"Employee: {staff.full_name}",
                f"Code: {staff.employee_code}   Role: {staff.designation}",
                f"Authorized Signature: {sig}",
            ]
            pdf = _build_simple_pdf(f"{header} - Staff ID Card", lines)
            doc = IssuedDocument(
                school_id=sid,
                template_id=tmpl_id,
                template_version=tmpl_ver,
                doc_type="id_card",
                document_number=doc_num,
                subject_type="staff",
                subject_id=staff.id,
                subject_name=staff.full_name,
                logo_snapshot_url=logo_url,
                header_snapshot=header,
                signature_snapshot=sig,
                metadata_json={"employee_code": staff.employee_code, "designation": staff.designation},
                pdf_bytes=pdf,
                status="issued",
                issued_by_user_id=actor.user_id,
            )
            db.add(doc)
            issued.append(doc)

    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="documents.id_cards.batch_issued",
        target_type="issued_document_batch",
        target_id=body.subject_type,
        metadata={"count": len(issued)},
    )
    return issued


async def issue_certificate(
    db: AsyncSession, actor: TenantContext, body: s.CertificateIssueRequest
) -> IssuedDocument:
    sid = actor.school_id
    if body.subject_type == "student":
        student = await db.scalar(
            select(Student).where(Student.school_id == sid, Student.id == body.subject_id)
        )
        if student is None:
            raise HTTPException(status_code=404, detail="Student not found")

        if body.doc_type == "leaving_certificate":
            closed_enr = await db.scalar(
                select(Enrolment).where(
                    Enrolment.school_id == sid,
                    Enrolment.student_id == student.id,
                    Enrolment.ends_on.is_not(None),
                )
            )
            if student.status not in EXIT_STUDENT_STATUSES and closed_enr is None:
                raise HTTPException(
                    status_code=409,
                    detail="Leaving certificate requires a recorded student exit decision",
                )
        subject_name = student.full_name
        ref_code = student.admission_no
    else:
        staff = await db.scalar(
            select(StaffProfile).where(StaffProfile.school_id == sid, StaffProfile.id == body.subject_id)
        )
        if staff is None:
            raise HTTPException(status_code=404, detail="Staff member not found")
        subject_name = staff.full_name
        ref_code = staff.employee_code

    tmpl_id, tmpl_ver, logo_url, header, sig, wording = await _resolve_template_snapshot(
        db, sid, body.doc_type
    )
    doc_num = f"CERT-{body.doc_type[:4].upper()}-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    lines = [
        f"Header: {header}",
        f"Logo: {logo_url or 'Default School Crest'}",
        f"Certificate No: {doc_num}   Template v{tmpl_ver}",
        f"Type: {body.doc_type.replace('_', ' ').title()}",
        f"Recipient: {subject_name} ({ref_code})",
        f"Issued Date: {date.today().isoformat()}",
        "------------------------------------------------------------------",
        wording or "This is to certify the record above as verified by the school administration.",
    ]
    if body.remarks:
        lines.append(f"Remarks: {body.remarks}")
    lines.extend(["------------------------------------------------------------------", f"Authorized Signature: {sig}"])

    pdf = _build_simple_pdf(f"{header} - {body.doc_type.replace('_', ' ').title()}", lines)
    doc = IssuedDocument(
        school_id=sid,
        template_id=tmpl_id,
        template_version=tmpl_ver,
        doc_type=body.doc_type,
        document_number=doc_num,
        subject_type=body.subject_type,
        subject_id=body.subject_id,
        subject_name=subject_name,
        logo_snapshot_url=logo_url,
        header_snapshot=header,
        signature_snapshot=sig,
        metadata_json={"remarks": body.remarks, "ref_code": ref_code},
        pdf_bytes=pdf,
        status="issued",
        issued_by_user_id=actor.user_id,
    )
    db.add(doc)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="documents.certificate.issued",
        target_type="issued_document",
        target_id=str(doc.id),
        metadata={"doc_type": body.doc_type, "document_number": doc_num},
    )
    return doc


async def list_issued_documents(
    db: AsyncSession, school_id: uuid.UUID, doc_type: str | None = None
) -> list[IssuedDocument]:
    stmt = select(IssuedDocument).where(IssuedDocument.school_id == school_id)
    if doc_type:
        stmt = stmt.where(IssuedDocument.doc_type == doc_type)
    rows = await db.scalars(stmt.order_by(IssuedDocument.issued_at.desc()))
    return list(rows)


async def get_issued_document_pdf(
    db: AsyncSession, school_id: uuid.UUID, doc_id: uuid.UUID
) -> tuple[str, bytes]:
    doc = await db.scalar(
        select(IssuedDocument).where(IssuedDocument.school_id == school_id, IssuedDocument.id == doc_id)
    )
    if doc is None:
        raise HTTPException(status_code=404, detail="Issued document not found")
    return doc.document_number, doc.pdf_bytes


async def run_resumable_bulk_batch(
    db: AsyncSession, actor: TenantContext, body: s.BulkDocumentBatchRequest
) -> s.BulkDocumentBatchOut:
    """Generate or resume a bulk document batch without creating duplicate document numbers."""
    sid = actor.school_id
    batch = await db.scalar(
        select(BulkDocumentBatch)
        .where(BulkDocumentBatch.school_id == sid, BulkDocumentBatch.batch_key == body.batch_key)
        .with_for_update()
    )
    stmt = (
        select(Student, Enrolment, Section)
        .join(
            Enrolment,
            and_(
                Enrolment.school_id == Student.school_id,
                Enrolment.student_id == Student.id,
                Enrolment.status == "active",
            ),
        )
        .join(Section, and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id))
        .where(Student.school_id == sid, Student.status == "active")
    )
    if body.section_id:
        stmt = stmt.where(Enrolment.section_id == body.section_id)
    if body.campus_id:
        stmt = stmt.where(Section.campus_id == body.campus_id)

    rows = (await db.execute(stmt.order_by(Enrolment.roll_no.asc()))).all()
    if batch is None:
        batch = BulkDocumentBatch(
            school_id=sid,
            batch_key=body.batch_key,
            doc_type=body.doc_type,
            campus_id=body.campus_id,
            section_id=body.section_id,
            total_count=len(rows),
            processed_count=0,
            status="running",
            created_by_user_id=actor.user_id,
        )
        db.add(batch)
        await db.flush()

    tmpl_id, tmpl_ver, logo_url, header, sig, _ = await _resolve_template_snapshot(
        db, sid, body.doc_type
    )
    newly_issued = 0
    for student, enr, sec in rows:
        doc_num = f"BLK-{body.batch_key}-{str(student.id)[:8].upper()}"
        exists = await db.scalar(
            select(IssuedDocument.id).where(
                IssuedDocument.school_id == sid, IssuedDocument.document_number == doc_num
            )
        )
        if exists is not None:
            continue
        pdf = _build_simple_pdf(
            f"{header} - {body.doc_type.replace('_', ' ').title()}",
            [
                f"Document No: {doc_num}",
                f"Student: {student.full_name} ({student.admission_no})",
                f"Section: {sec.name} (Roll {enr.roll_no})",
                f"Authorized Signature: {sig}",
            ],
        )
        db.add(
            IssuedDocument(
                school_id=sid,
                template_id=tmpl_id,
                template_version=tmpl_ver,
                doc_type=body.doc_type,
                document_number=doc_num,
                subject_type="student",
                subject_id=student.id,
                subject_name=student.full_name,
                logo_snapshot_url=logo_url,
                header_snapshot=header,
                signature_snapshot=sig,
                metadata_json={"batch_key": body.batch_key},
                pdf_bytes=pdf,
                status="issued",
                issued_by_user_id=actor.user_id,
            )
        )
        newly_issued += 1

    batch.processed_count = len(rows)
    batch.total_count = len(rows)
    batch.status = "completed"
    await db.flush()
    return s.BulkDocumentBatchOut(
        id=batch.id,
        batch_key=batch.batch_key,
        doc_type=batch.doc_type,
        total_count=batch.total_count,
        processed_count=batch.processed_count,
        newly_issued_count=newly_issued,
        status=batch.status,
    )
