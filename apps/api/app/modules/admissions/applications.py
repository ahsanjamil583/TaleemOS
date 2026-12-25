import base64
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.core.idempotency import compute_request_hash
from app.core.outbox import enqueue_outbox_event
from app.modules.approvals.models import ApprovalRequest
from app.modules.approvals.schemas import ApprovalRequestCreateRequest
from app.modules.approvals.service import open_request
from app.modules.files.scanner import quarantine_and_scan_file
from app.modules.setup.models import Section, ClassLevel
from app.modules.students.schemas import StudentCreateRequest, EnrolmentCreateRequest
from app.modules.students.service import insert_student, insert_enrolment
from app.modules.tenancy.models import Campus, SchoolYear
from . import schemas as s
from .models import AdmissionForm, Application, Attachment, Enquiry, Intake
from .service import receipt, audit, lock


async def config(db, sid):
    form = await db.get(AdmissionForm, sid)
    if form:
        return s.FormConfig(version=form.version, definition=form.definition)
    return s.FormConfig(version=0, definition=s.FormDefinition(fields=[],documents=[],review_days=7))


async def configure(db, actor, body):
    await lock(db, actor.school_id)
    current = await config(db, actor.school_id)
    if body.version != current.version:
        raise HTTPException(409, "Reload the current form")
    await db.merge(AdmissionForm(school_id=actor.school_id, version=current.version+1,
                                definition=body.definition.model_dump()))
    await audit(db, actor.school_id, actor, "application.configured", actor.school_id)
    return await config(db, actor.school_id)


def validate_answers(fields, answers):
    if set(answers) - {f.label for f in fields}:
        raise HTTPException(422, "Unknown application fields")
    for f in fields:
        value = answers.get(f.label)
        if value in (None, "", False):
            if f.required:
                raise HTTPException(422, f"Required field: {f.label}")
            if value is not False:
                continue
        valid = isinstance(value, str) and len(value)<=1000
        if f.kind == "checkbox":
            valid = isinstance(value, bool)
        elif f.kind == "dropdown":
            valid = value in f.options
        elif f.kind == "date":
            try:
                valid = date.fromisoformat(value).isoformat() == value
            except (ValueError, TypeError):
                valid = False
        if not valid:
            raise HTTPException(422, f"Invalid field: {f.label}")


async def submit(db, sid, actor, request, key, body):
    item, replay = await receipt(db, sid, actor, request, key, body, "application")
    if replay:
        return s.Reference(reference=item.id)
    form = await config(db, sid)
    if body.form_version != form.version:
        raise HTTPException(409, "Form changed. Reload and check the fields.")
    validate_answers(form.definition.fields, body.answers)
    if body.enquiry_reference:
        lead = await db.scalar(select(Enquiry).join(Intake, Intake.enquiry_id == Enquiry.id)
             .where(Enquiry.school_id == sid, Intake.id == body.enquiry_reference,
                    Intake.operation == "enquiry").with_for_update())
        if not lead or phone_digits(lead.phone) != phone_digits(body.phone):
            raise HTTPException(422, "Invalid enquiry reference or phone")
        if lead.stage != "enrolled":
            lead.stage = "applied"
        lead.version += 1
        item.enquiry_id = lead.id
    row = Application(school_id=sid, reference=item.id, enquiry_id=item.enquiry_id,
          name=body.name, phone=body.phone, consent=body.consent, definition=form.definition.model_dump(),
          answers=body.answers, review_at=datetime.now(timezone.utc)+timedelta(days=form.definition.review_days))
    db.add(row)
    await db.flush()
    if row.consent and row.definition["documents"]:
        event = await enqueue_outbox_event(db,school_id=sid,event_type="application.reminder",
            aggregate_type="application",aggregate_id=str(row.id),payload={})
        event.next_attempt_at = row.review_at - timedelta(hours=24)
    await audit(db,sid,actor,"application.submitted",row.id)
    return s.Reference(reference=item.id)


def phone_digits(value):
    return "".join(c for c in value if c.isdigit())


def state(row, req):
    if row.student_id:
        return "admitted"
    if not req:
        return "submitted"
    if req.status == "pending" and req.expires_at <= datetime.now(timezone.utc):
        return "expired"
    return req.status


async def load(db,sid,uid, public=False):
    row = await db.scalar(select(Application).where(Application.school_id == sid,
        (Application.reference if public else Application.id) == uid).with_for_update())
    if not row:
        raise HTTPException(404,"Application unavailable")
    req = await db.get(ApprovalRequest,row.request_id) if row.request_id else None
    return row,req


async def documents(db,sid,ids):
    result = defaultdict(list)
    for d in await db.scalars(select(Attachment).where(Attachment.school_id == sid,
                             Attachment.application_id.in_(ids))):
        result[d.application_id].append(s.Document(id=d.id,label=d.label,status=d.status))
    return result


def missing(row,docs):
    done = {d.label for d in docs if d.status == "approved"}
    return [k for k in row.definition["documents"] if k not in done]


async def prepare_reminder(db,event):
    from uuid import UUID
    row = await db.get(Application,UUID(event.aggregate_id))
    if not row or row.school_id != event.school_id or not row.consent or row.review_at <= datetime.now(timezone.utc):
        return False
    pending = missing(row,(await documents(db,row.school_id,[row.id]))[row.id])
    if not pending:
        return False
    event.payload = {"missing":pending,"review_at":row.review_at.isoformat()}
    return True


async def sections(db,sid):
    rows = await db.execute(select(Section.id,Section.name,Campus.name,SchoolYear.name,ClassLevel.id,ClassLevel.name)
        .join(ClassLevel,ClassLevel.id == Section.class_level_id)
        .join(Campus,Campus.id == Section.campus_id).join(SchoolYear,SchoolYear.id == Section.school_year_id)
        .where(Section.school_id == sid).order_by(SchoolYear.starts_on.desc(),Campus.name,Section.name))
    return [s.SectionOption(id=i,label=f"{c} · {y} · {n}",class_id=cid,class_name=cn) for i,n,c,y,cid,cn in rows]


async def candidates(db,actor,cursor):
    sid = actor.school_id
    stmt = select(Application,ApprovalRequest).outerjoin(ApprovalRequest,
        ApprovalRequest.id == Application.request_id).where(Application.school_id == sid)
    if cursor:
        stmt = stmt.where(Application.id > cursor)
    rows = (await db.execute(stmt.order_by(Application.id).limit(51))).all()
    docs = await documents(db,sid,[r.id for r,_ in rows[:50]])
    items = [s.Candidate(id=r.id,version=r.version,reference=r.reference,name=r.name,
        phone=r.phone,consent=r.consent,answers=r.answers,documents=docs[r.id],
        missing=missing(r,docs[r.id]),review_at=r.review_at,assessment_at=r.assessment_at,
        assessment_note=r.assessment_note,status=state(r,req),request_id=r.request_id,
        student_id=r.student_id) for r,req in rows[:50]]
    return s.Applications(items=items,sections=await sections(db,sid),
                          next_cursor=items[-1].id if len(rows)>50 else None)


def editable(row,req):
    if state(row,req) in {"admitted","pending","approved"}:
        raise HTTPException(409,"Application is locked for review or already admitted")


async def upload(db,sid,actor,request,uid,body,key):
    row,req = await load(db,sid,uid,public=not actor)
    item,replay = await receipt(db,sid,actor,request,key,body,f"upload.{row.id}")
    if replay:
        return s.Scan(label=body.label,status=item.message)
    editable(row,req)
    if body.label not in missing(row,(await documents(db,sid,[row.id]))[row.id]):
        raise HTTPException(409,"Document is not outstanding")
    try:
        raw = base64.b64decode(body.content_base64,validate=True)
    except ValueError:
        raise HTTPException(422,"Invalid file encoding")
    settings = request.app.state.settings
    scan = await run_in_threadpool(quarantine_and_scan_file,storage_root=settings.local_storage_root,
        school_id=sid,filename=body.filename,declared_content_type=body.content_type,raw_bytes=raw,
        max_bytes=settings.max_upload_bytes)
    item.message = scan.scan_status
    doc = Attachment(school_id=sid,application_id=row.id,label=body.label,status=scan.scan_status,
        storage_key=scan.storage_key if scan.scan_status=="approved" else None,
        content_type=scan.detected_content_type,digest=scan.sha256_hex)
    db.add(doc)
    row.version += 1
    await db.flush()
    await audit(db,sid,actor,"document."+scan.scan_status,doc.id)
    return s.Scan(label=body.label,status=scan.scan_status)


async def download(db,actor,uid,doc_id,settings):
    doc = await db.scalar(select(Attachment).where(Attachment.id==doc_id,
          Attachment.application_id==uid, Attachment.school_id==actor.school_id))
    if not doc or doc.status!="approved" or not doc.storage_key:
        raise HTTPException(404,"Document unavailable")
    path = Path(settings.local_storage_root)/"approved"/doc.storage_key
    if not path.is_file():
        raise HTTPException(404,"Document unavailable")
    await audit(db,actor.school_id,actor,"document.downloaded",doc.id)
    return path,doc.content_type


async def review(db,actor,uid,body):
    sid = actor.school_id
    row,req = await load(db,sid,uid)
    editable(row,req)
    if row.version != body.expected_version:
        raise HTTPException(409,"Stale application")
    row.version += 1
    if isinstance(body,s.Assessment):
        row.assessment_at,row.assessment_note = body.assessment_at,body.note
        await audit(db,sid,actor,"application.assessment",uid)
    else:
        if missing(row,(await documents(db,sid,[uid]))[uid]):
            raise HTTPException(409,"Required documents missing")
        if row.assessment_at and (row.assessment_at>datetime.now(timezone.utc) or not row.assessment_note):
            raise HTTPException(409,"Complete the scheduled assessment first")
        req = await open_request(db,actor,ApprovalRequestCreateRequest(domain="admissions",
            target_type="application",target_id=str(uid)),row.version)
        row.request_id = req.id
        await audit(db,sid,actor,"application.review",uid)


async def admit(db,actor,uid,body):
    sid = actor.school_id
    row,req = await load(db,sid,uid)
    digest = compute_request_hash(body)
    if row.student_id and row.admission_digest == digest:
        return s.Converted(student_id=row.student_id)
    if (not req or req.domain!="admissions" or req.target_type!="application" or req.target_id!=str(uid)
        or state(row,req)!="approved" or req.target_version!=row.version or row.version!=body.expected_version
        or missing(row,(await documents(db,sid,[uid]))[uid])):
        raise HTTPException(409,"A current approval and complete documents are required")
    student = await insert_student(db,actor,StudentCreateRequest(admission_no=body.admission_no,full_name=row.name))
    enr = await insert_enrolment(db,actor,EnrolmentCreateRequest(student_id=student.id,section_id=body.section_id,
                          roll_no=body.roll_no, starts_on=body.starts_on))
    from app.modules.finance.service import issue_admission_fee_hook
    await issue_admission_fee_hook(db, actor, student.id, enr.id, body.section_id, body.starts_on)
    row.student_id,row.admission_digest = student.id,digest
    row.version += 1
    if row.enquiry_id:
        lead = await db.get(Enquiry,row.enquiry_id,with_for_update=True)
        lead.stage,lead.follow_up = "enrolled",None
        lead.version += 1
    await audit(db,sid,actor,"application.admitted",uid)
    return s.Converted(student_id=student.id)
