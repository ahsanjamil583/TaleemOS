import uuid
from dataclasses import replace
from datetime import date

from pathlib import Path

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.config import get_settings
from app.core.tenancy import TenantContext
from app.modules.documents import designs, kit
from app.modules.documents import schemas as s
from app.modules.documents.models import BulkDocumentBatch, IssuedDocument, PrintTemplate
from app.modules.files.models import StoredFile
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.setup.models import ClassLevel, SchoolSetting, Section
from app.modules.staff.models import StaffProfile
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import School, SchoolYear

EXIT_STUDENT_STATUSES = frozenset({"withdrawn", "transferred", "graduated", "left"})
LOGO_PREFIX = "file:"


async def create_print_template(
    db: AsyncSession, actor: TenantContext, body: s.PrintTemplateCreate
) -> PrintTemplate:
    sid = actor.school_id
    if body.logo_url and body.logo_url.startswith(LOGO_PREFIX) and await load_logo(db, sid, body.logo_url) is None:
        raise HTTPException(status_code=422, detail="The logo must be a PNG or JPG picture uploaded by this school")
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
            f"{tmpl.authorized_signer_name.strip()} ({tmpl.signature_label})"
            if (tmpl.authorized_signer_name or "").strip()
            else tmpl.signature_label
        )
        return tmpl.id, tmpl.version, tmpl.logo_url, tmpl.header_text, sig, tmpl.body_wording
    return None, 1, None, school_name, "Principal", ""


async def load_logo(db: AsyncSession, school_id: uuid.UUID, logo_url: str | None):
    """Read a logo uploaded by this school. Web addresses are never fetched by the server."""
    if not logo_url or not logo_url.startswith(LOGO_PREFIX):
        return None
    try:
        file_id = uuid.UUID(logo_url.removeprefix(LOGO_PREFIX))
    except ValueError:
        return None
    stored = await db.scalar(
        select(StoredFile).where(
            StoredFile.school_id == school_id, StoredFile.id == file_id, StoredFile.scan_status == "approved"
        )
    )
    if stored is None:
        return None
    path = Path(get_settings().local_storage_root) / "approved" / stored.storage_key
    raw = await run_in_threadpool(lambda: path.read_bytes() if path.is_file() else None)
    return await run_in_threadpool(kit.open_logo, raw)


async def school_contact(db: AsyncSession, school_id: uuid.UUID) -> str:
    branding = await db.scalar(
        select(SchoolSetting.value).where(
            SchoolSetting.school_id == school_id, SchoolSetting.key == "branding_policy"
        )
    )
    values = [(branding or {}).get(key) for key in ("contact_phone", "contact_email")]
    return "  •  ".join(str(value) for value in values if value)


async def build_letterhead(
    db: AsyncSession, school_id: uuid.UUID, doc_type: str, header: str, sig: str, logo_url: str | None, wording: str = ""
) -> designs.Letterhead:
    school, title = designs.split_header(header, doc_type)
    signer, role = designs.split_signature(sig)
    return designs.Letterhead(
        school=school,
        title=title,
        signer=signer,
        role=role,
        logo=await load_logo(db, school_id, logo_url),
        contact=await school_contact(db, school_id),
        wording=wording.strip(),
    )


async def load_people(
    db: AsyncSession, school_id: uuid.UUID, students: list[Student]
) -> dict[uuid.UUID, designs.Person]:
    """Collect what the designs print about each student: class, dates and parent."""
    ids = [student.id for student in students]
    if not ids:
        return {}
    people = {
        student.id: designs.Person(
            name=student.full_name,
            ref=student.admission_no,
            active=student.status not in EXIT_STUDENT_STATUSES,
            gender=student.gender or "",
            born=student.date_of_birth,
        )
        for student in students
    }
    enrolments = await db.execute(
        select(Enrolment, Section.name, ClassLevel.name, SchoolYear.ends_on)
        .join(Section, and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id))
        .join(ClassLevel, and_(ClassLevel.school_id == Section.school_id, ClassLevel.id == Section.class_level_id))
        .join(
            SchoolYear,
            and_(SchoolYear.school_id == Enrolment.school_id, SchoolYear.id == Enrolment.school_year_id),
        )
        .where(Enrolment.school_id == school_id, Enrolment.student_id.in_(ids))
        # Oldest first and the active one last, so the current class wins.
        .order_by((Enrolment.status == "active").asc(), Enrolment.starts_on.asc())
    )
    for enrolment, section, level, year_end in enrolments:
        person = people[enrolment.student_id]
        person.class_name = section if section.lower().startswith(level.lower()) else f"{level} - {section}"
        person.roll = enrolment.roll_no
        person.joined = min(filter(None, (person.joined, enrolment.starts_on)))
        person.left = enrolment.ends_on
        person.valid_until = year_end
    links = await db.execute(
        select(StudentGuardianLink.student_id, StudentGuardianLink.relationship_type, Guardian.full_name)
        .join(
            Guardian,
            and_(Guardian.school_id == StudentGuardianLink.school_id, Guardian.id == StudentGuardianLink.guardian_id),
        )
        .where(
            StudentGuardianLink.school_id == school_id,
            StudentGuardianLink.student_id.in_(ids),
            StudentGuardianLink.verification_status == "verified",
            StudentGuardianLink.revoked_at.is_(None),
        )
        .order_by(StudentGuardianLink.created_at.asc())
    )
    for student_id, relation, name in links:
        person = people[student_id]
        if relation.strip().lower() == "father":
            person.father = person.father or name
        else:
            person.guardian = person.guardian or name
    return people


def _staff_person(staff: StaffProfile) -> designs.Person:
    return designs.Person(
        name=staff.full_name,
        ref=staff.employee_code,
        staff=True,
        active=staff.status == "active",
        designation=staff.designation,
        qualification=staff.qualification or "",
        joined=staff.joined_on,
    )


async def _draw(
    head: designs.Letterhead, doc_type: str, number: str, person: designs.Person, remarks: str = ""
) -> bytes:
    # Drawing is CPU work; a thread keeps the server answering during a large batch.
    return await run_in_threadpool(designs.render, doc_type, replace(head, number=number), person, remarks)


async def preview_template(db: AsyncSession, actor: TenantContext, body: s.DocumentDesignPreviewRequest) -> bytes:
    """Draw the design with made-up details, as a picture. Nothing is saved."""
    _, _, logo_url, header, sig, wording = await _resolve_template_snapshot(db, actor.school_id, body.doc_type)
    if body.authorized_signer_name is not None:
        signer = body.authorized_signer_name.strip()
        sig = f"{signer} ({body.signature_label})" if signer else body.signature_label
    head = await build_letterhead(
        db,
        actor.school_id,
        body.doc_type,
        body.header_text.strip() or header,
        sig,
        body.logo_url or logo_url,
        wording if body.body_wording is None else body.body_wording,
    )
    return await run_in_threadpool(lambda: kit.picture(designs.sample(body.doc_type, head)))


async def issue_id_card_batch(
    db: AsyncSession, actor: TenantContext, body: s.IdCardBatchRequest
) -> list[IssuedDocument]:
    sid = actor.school_id
    tmpl_id, tmpl_ver, logo_url, header, sig, wording = await _resolve_template_snapshot(
        db, sid, "id_card"
    )
    head = await build_letterhead(db, sid, "id_card", header, sig, logo_url, wording)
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
        people = await load_people(db, sid, [row[0] for row in rows])
        for student, enr, sec, cls in rows:
            doc_num = f"IDC-{date.today().strftime('%Y%m%d')}-{str(student.id)[:8].upper()}-{uuid.uuid4().hex[:4].upper()}"
            pdf = await _draw(head, "id_card", doc_num, people[student.id])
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
            pdf = await _draw(head, "id_card", doc_num, _staff_person(staff))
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
        person = (await load_people(db, sid, [student]))[student.id]
    else:
        staff = await db.scalar(
            select(StaffProfile).where(StaffProfile.school_id == sid, StaffProfile.id == body.subject_id)
        )
        if staff is None:
            raise HTTPException(status_code=404, detail="Staff member not found")
        subject_name = staff.full_name
        ref_code = staff.employee_code
        person = _staff_person(staff)

    tmpl_id, tmpl_ver, logo_url, header, sig, wording = await _resolve_template_snapshot(
        db, sid, body.doc_type
    )
    doc_num = f"CERT-{body.doc_type[:4].upper()}-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    head = await build_letterhead(db, sid, body.doc_type, header, sig, logo_url, wording)
    pdf = await _draw(head, body.doc_type, doc_num, person, body.remarks)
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

    tmpl_id, tmpl_ver, logo_url, header, sig, wording = await _resolve_template_snapshot(
        db, sid, body.doc_type
    )
    head = await build_letterhead(db, sid, body.doc_type, header, sig, logo_url, wording)
    people = await load_people(db, sid, [row[0] for row in rows])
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
        pdf = await _draw(head, body.doc_type, doc_num, people[student.id])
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
