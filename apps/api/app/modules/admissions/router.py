from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request

from . import schemas as s, service
from app.core.policy import require_school_permission
from .models import Website
from . import applications as apps
from fastapi.responses import FileResponse

router = APIRouter(tags=["admissions"])
school = "/schools/{school_id}"
office = Depends(require_school_permission("students.manage"))
publisher = Depends(require_school_permission("setup.manage"))
published = Depends(service.public)
Key = Annotated[UUID, Header(alias="Idempotency-Key")]


@router.get("/public/{slug}", operation_id="readPublicSite")
async def read_site(ctx=published) -> s.PublicSite:
    _, school_row, page = ctx
    return s.PublicSite(name=school_row.name, page=page)


@router.get(school + "/website", operation_id="previewSchoolWebsite")
async def preview(ctx=publisher) -> s.Editor:
    db, actor = ctx
    return service.editor(await db.get(Website, actor.school_id))


@router.put(school + "/website", operation_id="saveSchoolWebsite")
async def draft(body: s.Draft, ctx=publisher) -> s.Editor:
    return await service.save_site(*ctx, body)


@router.post(school + "/website/publish", operation_id="publishSchoolWebsite")
async def publish(body: s.Version, key: Key, ctx=publisher) -> s.Editor:
    return await service.publish(*ctx, body, key)


@router.post("/public/{slug}/enquiries", operation_id="sendPublicEnquiry")
async def send(body: s.Message, request: Request, key: Key, ctx=published) -> s.Reference:
    from app.modules.auth.service import check_db_throttle, get_client_ip, record_db_attempt

    db = ctx[0]
    ip_bucket = f"pub_enq:{get_client_ip(request)}"
    await check_db_throttle(db, ip_bucket, max_attempts=10, window_seconds=300)
    await record_db_attempt(db, ip_bucket)
    return await service.contact(db, ctx[1].id, None, request, key, body)


@router.post(school + "/enquiries", operation_id="recordEnquiry")
async def record(body: s.OfficeMessage, request: Request, key: Key, ctx=office) -> s.Reference:
    return await service.contact(ctx[0], ctx[1].school_id, ctx[1], request, key, body)


@router.get(school + "/enquiries", operation_id="enquiryQueue")
async def enquiries(mine: bool = False, cursor: UUID | None = None, ctx=office) -> s.Queue:
    return await service.queue(*ctx, mine, cursor)


@router.put(school + "/enquiries/{uid}", operation_id="assignEnquiry", status_code=204)
async def assign(uid: UUID, body: s.Assignment, ctx=office):
    await service.assign(*ctx, uid, body)


@router.get("/public/{slug}/form", operation_id="publicAdmissionForm")
async def public_form(ctx=published) -> s.FormConfig:
    return await apps.config(ctx[0],ctx[1].id)


@router.get(school+"/admission-form", operation_id="readAdmissionForm")
async def staff_form(ctx=Depends(require_school_permission("setup.manage","students.manage"))) -> s.FormConfig:
    return await apps.config(ctx[0],ctx[1].school_id)


@router.put(school+"/admission-form", operation_id="configureAdmissionForm")
async def save_form(body:s.FormConfig,ctx=publisher) -> s.FormConfig:
    return await apps.configure(*ctx,body)


@router.post("/public/{slug}/applications", operation_id="applyOnline")
async def apply(body:s.Submission,request:Request,key:Key,ctx=published) -> s.Reference:
    return await apps.submit(ctx[0],ctx[1].id,None,request,key,body)


@router.post(school+"/applications", operation_id="applyAtReception")
async def reception(body:s.Submission,request:Request,key:Key,ctx=office) -> s.Reference:
    return await apps.submit(ctx[0],ctx[1].school_id,ctx[1],request,key,body)


@router.get(school+"/applications", operation_id="listApplications")
async def applications(cursor:UUID|None=None,ctx=office) -> s.Applications:
    return await apps.candidates(*ctx,cursor)


@router.post("/public/{slug}/documents", operation_id="sendApplicationDocument")
async def send_document(body:s.Upload,request:Request,key:Key,
        reference:Annotated[UUID,Header(alias="Application-Reference")],ctx=published) -> s.Scan:
    return await apps.upload(ctx[0],ctx[1].id,None,request,reference,body,key)


@router.post(school+"/applications/{uid}/documents", operation_id="stageApplicationDocument")
async def stage(uid:UUID,body:s.Upload,request:Request,key:Key,ctx=office) -> s.Scan:
    return await apps.upload(ctx[0],ctx[1].school_id,ctx[1],request,uid,body,key)


@router.get(school+"/applications/{uid}/documents/{doc_id}", operation_id="downloadApplicationDocument")
async def download(uid:UUID,doc_id:UUID,request:Request,ctx=office,
                   access=Depends(require_school_permission("files.read"))):
    path,mime=await apps.download(*ctx,uid,doc_id,request.app.state.settings)
    return FileResponse(path,media_type=mime,filename="document."+mime.split("/")[1],
                        headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})


@router.put(school+"/applications/{uid}/assessment",operation_id="scheduleAdmissionAssessment",status_code=204)
async def assess(uid:UUID,body:s.Assessment,ctx=office):
    await apps.review(*ctx,uid,body)


@router.post(school+"/applications/{uid}/review",operation_id="routeApplication",status_code=204)
async def route(uid:UUID,body:s.Version,ctx=office):
    await apps.review(*ctx,uid,body)


@router.post(school+"/applications/{uid}/admit",operation_id="admitApplication")
async def admit(uid:UUID,body:s.Admission,ctx=office) -> s.Converted:
    return await apps.admit(*ctx,uid,body)
