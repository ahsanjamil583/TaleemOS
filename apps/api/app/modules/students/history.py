from datetime import timedelta
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.audit import record_audit_event
from app.core.idempotency import compute_request_hash, check_idempotency_receipt, store_idempotency_receipt
from app.modules.admissions.applications import sections
from app.modules.attendance.models import AttendanceMark, AttendanceRegister
from app.modules.setup.models import Section
from app.modules.tenancy.models import Campus
from . import schemas as s
from .models import Student, Enrolment, Movement, school_day
from .service import insert_enrolment

RegisterKind = Literal["admissions","withdrawals","active","graduations"]


async def get_history(db,actor,uid):
    sid = actor.school_id
    if not await db.scalar(select(Student.id).where(Student.id==uid,Student.school_id==sid)):
        raise HTTPException(404,"Student unavailable")
    moves = (await db.scalars(select(Movement).where(Movement.student_id==uid,
        Movement.school_id==sid).order_by(Movement.effective_on))).all()
    placements = (await db.scalars(select(Enrolment).where(Enrolment.student_id==uid,
        Enrolment.school_id==sid).order_by(Enrolment.starts_on.desc()))).all()
    marks = await db.execute(select(AttendanceMark.enrolment_id,AttendanceRegister.register_date,
        AttendanceMark.status).join(AttendanceRegister,AttendanceRegister.id==AttendanceMark.register_id)
        .where(AttendanceMark.student_id==uid,AttendanceMark.school_id==sid)
        .order_by(AttendanceRegister.register_date.desc()))
    return s.StudentHistory(version=len(moves),movements=moves,placements=placements,
        sections=await sections(db,sid),attendance=[s.AttendanceHistory(
            enrolment_id=i,day=d,status=v) for i,d,v in marks])


async def move(db,actor,uid,body,key):
    sid = actor.school_id
    params=dict(school_id=sid,actor_user_id=actor.user_id,operation=f"student.move.{uid}",
                idempotency_key=str(key),request_hash=compute_request_hash(body))
    prior = await check_idempotency_receipt(db,**params)
    if prior:
        return s.MovementRecord.model_validate(prior.response_body)
    student = await db.scalar(select(Student).where(Student.id==uid,Student.school_id==sid).with_for_update())
    if not student:
        raise HTTPException(404,"Student unavailable")
    old = await db.scalar(select(Enrolment).where(Enrolment.school_id==sid,Enrolment.student_id==uid)
                           .order_by(Enrolment.starts_on.desc()).limit(1).with_for_update())
    moves = (await db.scalars(select(Movement).where(Movement.school_id==sid,
        Movement.student_id==uid).order_by(Movement.effective_on.desc()))).all()
    day = body.effective_on
    if (not old or old.id!=body.enrolment_id or len(moves)!=body.expected_version or
            day<=old.starts_on or (moves and day<=moves[0].effective_on)):
        raise HTTPException(409,"Reload the latest placement and choose a later date")
    ids = [old.section_id] + ([body.section_id] if body.section_id else [])
    await db.execute(select(Section.id).where(Section.school_id==sid,Section.id.in_(ids))
                     .order_by(Section.id).with_for_update())
    if body.section_id and await db.scalar(select(AttendanceRegister.id).where(
            AttendanceRegister.school_id==sid,AttendanceRegister.section_id==body.section_id,
            AttendanceRegister.register_date>=day).limit(1)):
        raise HTTPException(409,"Destination already has recorded attendance for this period")
    if body.kind=="readmission":
        if not moves or moves[0].kind!="withdrawal" or moves[0].from_id!=old.id:
            raise HTTPException(409,"Readmission requires a recorded withdrawal")
    else:
        if old.ends_on and day>old.ends_on+timedelta(days=1):
            raise HTTPException(409,"Placement already ended")
        if body.section_id==old.section_id:
            raise HTTPException(422,"Choose another section")
        if await db.scalar(select(AttendanceMark.id).join(AttendanceRegister,
            AttendanceRegister.id==AttendanceMark.register_id).where(AttendanceMark.school_id==sid,
            AttendanceMark.enrolment_id==old.id, AttendanceRegister.register_date>=day).limit(1)):
            raise HTTPException(409,"Cannot invalidate recorded attendance")
        old.ends_on = day-timedelta(days=1)
        await db.flush()
    target = None
    if body.section_id:
        target = await insert_enrolment(db,actor,s.EnrolmentCreateRequest(student_id=uid,
             section_id=body.section_id,roll_no=body.roll_no,starts_on=day),movement=True)
    event = Movement(school_id=sid,student_id=uid,actor_id=actor.user_id,from_id=old.id,
        to_id=target.id if target else None,kind=body.kind,reason=body.reason,effective_on=day)
    db.add(event)
    await db.flush()
    await record_audit_event(db,school_id=sid,actor_user_id=actor.user_id,actor_context="staff",
        action="student."+body.kind,target_type="student",target_id=str(uid),revision=len(moves)+1,
        metadata={"movement":str(event.id),"effective_on":day.isoformat()})
    result = s.MovementRecord.model_validate(event)
    await store_idempotency_receipt(db,**params,response_status=200,response_body=result.model_dump(mode="json"))
    return result


async def register(db,actor,kind,start,end,section_id,class_id):
    sid = actor.school_id
    if start and end and start>end:
        raise HTTPException(422,"End must follow start")
    exit_register = kind in ("withdrawals","graduations")
    day = Movement.effective_on if exit_register else Enrolment.starts_on
    link = Movement.from_id if exit_register else Movement.to_id
    stmt = (select(day,Student.admission_no,Student.full_name,Campus.name,Section.name,
            Movement.kind,Movement.reason).select_from(Enrolment)
            .join(Section,Section.id==Enrolment.section_id).join(Campus,Campus.id==Section.campus_id)
            .join(Student,Student.id==Enrolment.student_id).outerjoin(Movement,link==Enrolment.id)
            .where(Enrolment.school_id==sid))
    if exit_register:
        stmt=stmt.where(Movement.kind==("withdrawal" if kind=="withdrawals" else "graduation"))
    elif kind=="admissions":
        stmt=stmt.where(Movement.id.is_(None) | (Movement.kind=="readmission"))
    else:
        as_of = end or school_day(sid)
        stmt=stmt.where(Enrolment.starts_on<=as_of,Enrolment.ends_on.is_(None)|(Enrolment.ends_on>=as_of))
    if section_id:
        stmt=stmt.where(Section.id==section_id)
    if class_id:
        stmt=stmt.where(Section.class_level_id==class_id)
    if start:
        stmt=stmt.where(day>=start)
    if end:
        stmt=stmt.where(day<=end)
    rows = await db.execute(stmt.order_by(day,Student.admission_no,Enrolment.id))
    entries = [s.RegisterEntry(day=d,admission_no=a,name=n,section=f"{c} · {sec}",
        kind=k or "admission",reason=r) for d,a,n,c,sec,k,r in rows]
    await record_audit_event(db,school_id=sid,actor_user_id=actor.user_id,actor_context="staff",
        action="students.register",target_type="register",target_id=kind,metadata={"total":len(entries)})
    return s.StudentRegister(entries=entries,total=len(entries),sections=await sections(db,sid))
