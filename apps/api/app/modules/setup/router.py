from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.setup.models import (
    ClassLevel,
    SchoolCalendar,
    SchoolSetting,
    Section,
    Subject,
    Term,
)
from app.modules.setup.schemas import (
    CalendarSummary,
    CalendarUpsertRequest,
    CampusCreateRequest,
    ClassCreateRequest,
    ClassSummary,
    SchoolSettingResponse,
    SchoolSettingUpdateRequest,
    SectionCreateRequest,
    SectionSummary,
    SettingKey,
    SetupStateResponse,
    SetupStepStatus,
    SubjectCreateRequest,
    SubjectSummary,
    TermCreateRequest,
    TermSummary,
    YearCreateRequest,
    YearSummary,
    validate_typed_setting,
)
from app.modules.tenancy.models import Campus, SchoolYear
from app.modules.tenancy.schemas import CampusSummary

router = APIRouter(prefix="/schools/{school_id}", tags=["setup"])


@router.get("/setup/state", response_model=SetupStateResponse, operation_id="getSetupState")
async def get_setup_state(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> SetupStateResponse:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "campuses.read")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    campuses = (
        await session.scalars(select(Campus).where(Campus.school_id == tenant.school_id))
    ).all()
    years = (
        await session.scalars(
            select(SchoolYear)
            .where(SchoolYear.school_id == tenant.school_id)
            .order_by(SchoolYear.starts_on.desc())
        )
    ).all()
    terms = (
        await session.scalars(
            select(Term).where(Term.school_id == tenant.school_id).order_by(Term.starts_on.asc())
        )
    ).all()
    classes = (
        await session.scalars(
            select(ClassLevel)
            .where(ClassLevel.school_id == tenant.school_id)
            .order_by(ClassLevel.sort_order.asc(), ClassLevel.code.asc())
        )
    ).all()
    sections = (
        await session.scalars(
            select(Section).where(Section.school_id == tenant.school_id).order_by(Section.code.asc())
        )
    ).all()
    subjects = (
        await session.scalars(
            select(Subject).where(Subject.school_id == tenant.school_id).order_by(Subject.code.asc())
        )
    ).all()
    calendars = (
        await session.scalars(
            select(SchoolCalendar)
            .where(SchoolCalendar.school_id == tenant.school_id)
            .order_by(SchoolCalendar.name.asc())
        )
    ).all()
    settings = (
        await session.scalars(
            select(SchoolSetting)
            .where(SchoolSetting.school_id == tenant.school_id)
            .order_by(SchoolSetting.key.asc())
        )
    ).all()

    steps = [
        SetupStepStatus(key="campus", label="Campuses", completed=len(campuses) > 0, count=len(campuses)),
        SetupStepStatus(
            key="academic_year", label="Academic Year", completed=len(years) > 0, count=len(years)
        ),
        SetupStepStatus(key="terms", label="Terms", completed=len(terms) > 0, count=len(terms)),
        SetupStepStatus(
            key="classes_sections",
            label="Classes & Sections",
            completed=len(classes) > 0 and len(sections) > 0,
            count=len(sections),
        ),
        SetupStepStatus(
            key="subjects", label="Subjects", completed=len(subjects) > 0, count=len(subjects)
        ),
        SetupStepStatus(
            key="calendar",
            label="Working Days & Holidays",
            completed=len(calendars) > 0,
            count=len(calendars),
        ),
        SetupStepStatus(
            key="settings", label="School Policies", completed=len(settings) > 0, count=len(settings)
        ),
    ]

    first_incomplete = next((s.key for s in steps if not s.completed), steps[-1].key)
    all_completed = all(s.completed for s in steps)

    return SetupStateResponse(
        school_id=tenant.school_id,
        resume_step=first_incomplete,
        all_completed=all_completed,
        steps=steps,
        years=[YearSummary.model_validate(y) for y in years],
        terms=[TermSummary.model_validate(t) for t in terms],
        classes=[ClassSummary.model_validate(c) for c in classes],
        sections=[SectionSummary.model_validate(s) for s in sections],
        subjects=[SubjectSummary.model_validate(sub) for sub in subjects],
        calendars=[CalendarSummary.model_validate(cal) for cal in calendars],
        settings=[SchoolSettingResponse.model_validate(st) for st in settings],
    )


@router.post(
    "/setup/campuses",
    response_model=CampusSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createSetupCampus",
)
async def create_setup_campus(
    body: CampusCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> CampusSummary:
    session, tenant = tenant_db
    campus = Campus(
        school_id=tenant.school_id,
        code=body.code.strip(),
        name=body.name.strip(),
        is_default=body.is_default,
        status="active",
    )
    session.add(campus)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Campus code already exists in this school",
        )
    return CampusSummary.model_validate(campus)


@router.post(
    "/setup/years",
    response_model=YearSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createSetupYear",
)
async def create_setup_year(
    body: YearCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> YearSummary:
    session, tenant = tenant_db
    year = SchoolYear(
        school_id=tenant.school_id,
        campus_id=body.campus_id,
        code=body.code.strip(),
        name=body.name.strip(),
        starts_on=body.starts_on,
        ends_on=body.ends_on,
        is_current=body.is_current,
    )
    session.add(year)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Academic year code already exists or campus reference is invalid",
        )
    return YearSummary.model_validate(year)


@router.post(
    "/setup/terms",
    response_model=TermSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createSetupTerm",
)
async def create_setup_term(
    body: TermCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> TermSummary:
    session, tenant = tenant_db
    term = Term(
        school_id=tenant.school_id,
        school_year_id=body.school_year_id,
        code=body.code.strip(),
        name=body.name.strip(),
        starts_on=body.starts_on,
        ends_on=body.ends_on,
    )
    session.add(term)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Term code already exists in this academic year or year not found",
        )
    return TermSummary.model_validate(term)


@router.post(
    "/setup/classes",
    response_model=ClassSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createSetupClass",
)
async def create_setup_class(
    body: ClassCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> ClassSummary:
    session, tenant = tenant_db
    cls = ClassLevel(
        school_id=tenant.school_id,
        code=body.code.strip(),
        name=body.name.strip(),
        sort_order=body.sort_order,
    )
    session.add(cls)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Class code already exists in this school",
        )
    return ClassSummary.model_validate(cls)


@router.post(
    "/setup/sections",
    response_model=SectionSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createSetupSection",
)
async def create_setup_section(
    body: SectionCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> SectionSummary:
    session, tenant = tenant_db
    section = Section(
        school_id=tenant.school_id,
        campus_id=body.campus_id,
        school_year_id=body.school_year_id,
        class_level_id=body.class_level_id,
        code=body.code.strip(),
        name=body.name.strip(),
    )
    session.add(section)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate section code in this academic year and campus, or invalid reference",
        )
    return SectionSummary.model_validate(section)


@router.post(
    "/setup/subjects",
    response_model=SubjectSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createSetupSubject",
)
async def create_setup_subject(
    body: SubjectCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> SubjectSummary:
    session, tenant = tenant_db
    subject = Subject(
        school_id=tenant.school_id,
        code=body.code.strip(),
        name=body.name.strip(),
    )
    session.add(subject)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Subject code already exists in this school",
        )
    return SubjectSummary.model_validate(subject)


@router.post(
    "/setup/calendars",
    response_model=CalendarSummary,
    operation_id="upsertSetupCalendar",
)
async def upsert_setup_calendar(
    body: CalendarUpsertRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> CalendarSummary:
    session, tenant = tenant_db
    stmt = select(SchoolCalendar).where(
        SchoolCalendar.school_id == tenant.school_id,
        SchoolCalendar.school_year_id == body.school_year_id,
    )
    if body.campus_id is None:
        stmt = stmt.where(SchoolCalendar.campus_id.is_(None))
    else:
        stmt = stmt.where(SchoolCalendar.campus_id == body.campus_id)

    existing = await session.scalar(stmt)
    holiday_payload = [{"date": h.date.isoformat(), "label": h.label.strip()} for h in body.holidays]

    if existing is None:
        if body.expected_version != 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Calendar revision mismatch (expected_version must be 0 for new calendar)",
            )
        cal = SchoolCalendar(
            school_id=tenant.school_id,
            school_year_id=body.school_year_id,
            campus_id=body.campus_id,
            name=body.name.strip(),
            working_days=list(dict.fromkeys(body.working_days)),
            holidays=holiday_payload,
            version=1,
        )
        session.add(cal)
        try:
            await session.flush()
        except IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Invalid academic year or campus reference",
            )
        return CalendarSummary.model_validate(cal)

    if body.expected_version != existing.version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Calendar revision expired (current version is {existing.version})",
        )
    existing.name = body.name.strip()
    existing.working_days = list(dict.fromkeys(body.working_days))
    existing.holidays = holiday_payload
    existing.version += 1
    await session.flush()
    return CalendarSummary.model_validate(existing)


@router.patch(
    "/settings/{key}",
    response_model=SchoolSettingResponse,
    operation_id="updateSchoolSetting",
)
async def update_school_setting(
    key: SettingKey,
    body: SchoolSettingUpdateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> SchoolSettingResponse:
    session, tenant = tenant_db
    if key == "lesson_plan_policy":
        from app.modules.planning.service import review_policy

        if not (await review_policy(session, tenant)).can_configure:
            raise HTTPException(403, "Only a school-wide owner may change lesson plan review rules")
    try:
        validated_value = validate_typed_setting(key, body.value)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.errors(),
        )

    existing = await session.scalar(
        select(SchoolSetting).where(
            SchoolSetting.school_id == tenant.school_id,
            SchoolSetting.key == key,
        )
    )

    if existing is None:
        if body.expected_version != 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Settings revision expired (expected_version must be 0 for new setting)",
            )
        setting = SchoolSetting(
            school_id=tenant.school_id,
            key=key,
            value=validated_value,
            version=1,
            updated_by_user_id=tenant.user_id,
        )
        session.add(setting)
        await session.flush()
        await record_audit_event(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            actor_context=tenant.context_type,
            action="setting.updated",
            target_type="school_setting",
            target_id=key,
            revision=setting.version,
            reason=body.reason,
            metadata={"key": key, "value": validated_value},
        )
        return SchoolSettingResponse.model_validate(setting)

    if body.expected_version != existing.version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Settings revision expired (current version is {existing.version})",
        )
    existing.value = validated_value
    existing.version += 1
    existing.updated_by_user_id = tenant.user_id
    await session.flush()
    await session.refresh(existing)
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="setting.updated",
        target_type="school_setting",
        target_id=key,
        revision=existing.version,
        reason=body.reason,
        metadata={"key": key, "value": validated_value},
    )
    return SchoolSettingResponse.model_validate(existing)
