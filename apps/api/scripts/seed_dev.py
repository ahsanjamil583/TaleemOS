"""Idempotent development seed script for two fictional schools (School A and School B).

Refuses to run when APP_ENV is 'production'.
"""

import asyncio
import sys
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.core.db import create_db_engine  # noqa: E402
from app.core.policy import DEFAULT_ROLE_PERMISSIONS  # noqa: E402
from app.modules.auth.adapter import LocalTestIdentityAdapter  # noqa: E402
from app.modules.platform.models import (  # noqa: E402
    Plan,
    PlatformInvoice,
    Subscription,
    UsageMetric,
)
from app.modules.tenancy.models import (  # noqa: E402
    Campus,
    Membership,
    Role,
    RoleGrant,
    RolePermission,
    School,
    SchoolYear,
    User,
)

FICTIONAL_SCHOOLS = [
    {
        "slug": "school-a",
        "name": "Al-Noor Academy (Sample A)",
        "locale": "en",
        "owner_email": "owner.a@example.test",
        "owner_name": "Sample Owner A",
        "teacher_email": "teacher.a@example.test",
        "teacher_name": "Sample Teacher A",
    },
    {
        "slug": "school-b",
        "name": "Crescent Public School (Sample B)",
        "locale": "ur",
        "owner_email": "owner.b@example.test",
        "owner_name": "Sample Owner B",
        "teacher_email": "teacher.b@example.test",
        "teacher_name": "Sample Teacher B",
    },
]

DEFAULT_ROLES = [
    ("owner", "School Owner"),
    ("principal", "Principal"),
    ("teacher", "Teacher"),
    ("receptionist", "Receptionist"),
    ("accountant", "Accountant"),
]


async def _get_or_create_school(session: AsyncSession, spec: dict[str, str]) -> School:
    existing = await session.scalar(select(School).where(School.slug == spec["slug"]))
    if existing:
        return existing
    school = School(
        slug=spec["slug"],
        name=spec["name"],
        status="active",
        timezone="Asia/Karachi",
        locale=spec["locale"],
    )
    session.add(school)
    await session.flush()
    return school


async def _get_or_create_campus(session: AsyncSession, school: School) -> Campus:
    existing = await session.scalar(
        select(Campus).where(Campus.school_id == school.id, Campus.code == "MAIN")
    )
    if existing:
        return existing
    campus = Campus(
        school_id=school.id,
        code="MAIN",
        name="Main Campus",
        is_default=True,
        status="active",
    )
    session.add(campus)
    await session.flush()
    return campus


async def _get_or_create_year(
    session: AsyncSession, school: School, campus: Campus
) -> SchoolYear:
    existing = await session.scalar(
        select(SchoolYear).where(SchoolYear.school_id == school.id, SchoolYear.code == "2026-27")
    )
    if existing:
        return existing
    year = SchoolYear(
        school_id=school.id,
        campus_id=campus.id,
        code="2026-27",
        name="Academic Year 2026-27",
        starts_on=date(2026, 4, 1),
        ends_on=date(2027, 3, 31),
        is_current=True,
    )
    session.add(year)
    await session.flush()
    return year


async def _get_or_create_role(
    session: AsyncSession, school: School, code: str, name: str
) -> Role:
    existing = await session.scalar(
        select(Role).where(Role.school_id == school.id, Role.code == code)
    )
    if existing is None:
        existing = Role(school_id=school.id, code=code, name=name, is_system=True)
        session.add(existing)
        await session.flush()

    for perm_key in DEFAULT_ROLE_PERMISSIONS.get(code, ()):
        perm_exists = await session.scalar(
            select(RolePermission.id).where(
                RolePermission.school_id == school.id,
                RolePermission.role_id == existing.id,
                RolePermission.permission_key == perm_key,
            )
        )
        if perm_exists is None:
            session.add(
                RolePermission(
                    school_id=school.id,
                    role_id=existing.id,
                    permission_key=perm_key,
                )
            )
    return existing


async def _get_or_create_user(
    session: AsyncSession, email: str, full_name: str, password_hash: str
) -> User:
    existing = await session.scalar(select(User).where(User.email == email))
    if existing:
        if not existing.password_hash:
            existing.password_hash = password_hash
        return existing
    user = User(
        email=email,
        full_name=full_name,
        account_state="active",
        password_hash=password_hash,
    )
    session.add(user)
    await session.flush()
    return user


async def _get_or_create_staff_membership(
    session: AsyncSession, school: School, user: User
) -> Membership:
    existing = await session.scalar(
        select(Membership).where(
            Membership.school_id == school.id,
            Membership.user_id == user.id,
            Membership.context_type == "staff",
        )
    )
    if existing:
        return existing
    membership = Membership(
        school_id=school.id,
        user_id=user.id,
        context_type="staff",
        status="active",
    )
    session.add(membership)
    await session.flush()
    return membership


async def _ensure_grant(
    session: AsyncSession,
    school: School,
    membership: Membership,
    role: Role,
    campus: Campus | None,
) -> None:
    query = select(RoleGrant).where(
        RoleGrant.school_id == school.id,
        RoleGrant.membership_id == membership.id,
        RoleGrant.role_id == role.id,
    )
    if campus is None:
        query = query.where(RoleGrant.campus_id.is_(None))
    else:
        query = query.where(RoleGrant.campus_id == campus.id)

    existing = await session.scalar(query)
    if existing:
        return
    session.add(
        RoleGrant(
            school_id=school.id,
            membership_id=membership.id,
            role_id=role.id,
            campus_id=campus.id if campus else None,
        )
    )


DEFAULT_PLANS = [
    {
        "code": "starter",
        "name": "Starter",
        "monthly_price_paisa": 199900,
        "max_students": 150,
        "max_campuses": 1,
        "included_modules": ["core", "rbac", "attendance", "billing", "exams"],
    },
    {
        "code": "professional",
        "name": "Professional",
        "monthly_price_paisa": 499900,
        "max_students": 500,
        "max_campuses": 3,
        "included_modules": ["core", "rbac", "attendance", "billing", "exams", "library"],
    },
    {
        "code": "premium",
        "name": "Premium",
        "monthly_price_paisa": 999900,
        "max_students": 1000,
        "max_campuses": 10,
        "included_modules": [
            "core",
            "rbac",
            "attendance",
            "billing",
            "exams",
            "library",
            "transport",
        ],
    },
]


async def _get_or_create_plan(session: AsyncSession, spec: dict) -> Plan:
    existing = await session.scalar(select(Plan).where(Plan.code == spec["code"]))
    if existing:
        return existing
    plan = Plan(
        code=spec["code"],
        name=spec["name"],
        monthly_price_paisa=spec["monthly_price_paisa"],
        max_students=spec["max_students"],
        max_campuses=spec["max_campuses"],
        included_modules=spec["included_modules"],
        is_active=True,
    )
    session.add(plan)
    await session.flush()
    return plan


async def _ensure_subscription_and_usage(
    session: AsyncSession,
    school: School,
    plan: Plan,
    sub_status: str,
) -> None:
    today = date.today()
    sub = await session.scalar(select(Subscription).where(Subscription.school_id == school.id))
    if sub is None:
        sub = Subscription(
            school_id=school.id,
            plan_id=plan.id,
            status=sub_status,
            trial_ends_on=today + timedelta(days=14) if sub_status == "trial" else None,
            current_period_end=today + timedelta(days=30) if sub_status == "active" else None,
        )
        session.add(sub)
        await session.flush()

        inv_num = f"SAAS-SEED-{school.slug.upper()}"
        inv_exists = await session.scalar(
            select(PlatformInvoice.id).where(PlatformInvoice.invoice_number == inv_num)
        )
        if inv_exists is None and sub_status == "active":
            session.add(
                PlatformInvoice(
                    subscription_id=sub.id,
                    school_id=school.id,
                    invoice_number=inv_num,
                    amount_paisa=plan.monthly_price_paisa,
                    currency="PKR",
                    status="paid",
                    period_start=today,
                    period_end=today + timedelta(days=30),
                )
            )

        for mkey, mval in (("storage_bytes", 1048576), ("messages_sent", 0)):
            session.add(UsageMetric(school_id=school.id, metric_key=mkey, metric_value=mval))


async def seed() -> None:
    settings = get_settings()
    if settings.app_env.strip().lower() == "production":
        raise RuntimeError("Demo seeding is forbidden when APP_ENV=production.")

    engine = create_db_engine(settings)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    adapter = LocalTestIdentityAdapter()
    dev_password_hash = adapter.hash_password("TaleemOS!Dev123")

    try:
        async with session_factory() as session:
            async with session.begin():
                plans_by_code = {}
                for plan_spec in DEFAULT_PLANS:
                    plans_by_code[plan_spec["code"]] = await _get_or_create_plan(session, plan_spec)

                operator_user = await _get_or_create_user(
                    session, "platform.op@example.test", "Sample Platform Operator", dev_password_hash
                )
                operator_user.is_platform_operator = True

                multi_user = await _get_or_create_user(
                    session, "multi.staff@example.test", "Sample Multi-School Staff", dev_password_hash
                )
                for spec in FICTIONAL_SCHOOLS:
                    school = await _get_or_create_school(session, spec)
                    plan_code = "professional" if spec["slug"] == "school-a" else "starter"
                    sub_status = "active" if spec["slug"] == "school-a" else "trial"
                    await _ensure_subscription_and_usage(
                        session, school, plans_by_code[plan_code], sub_status
                    )
                    campus = await _get_or_create_campus(session, school)
                    north_campus = await session.scalar(
                        select(Campus).where(Campus.school_id == school.id, Campus.code == "NORTH")
                    )
                    if north_campus is None:
                        session.add(
                            Campus(
                                school_id=school.id,
                                code="NORTH",
                                name="North Campus",
                                is_default=False,
                                status="active",
                            )
                        )
                        await session.flush()
                    await _get_or_create_year(session, school, campus)

                    roles_by_code = {}
                    for code, name in DEFAULT_ROLES:
                        roles_by_code[code] = await _get_or_create_role(session, school, code, name)

                    owner_user = await _get_or_create_user(
                        session, spec["owner_email"], spec["owner_name"], dev_password_hash
                    )
                    owner_membership = await _get_or_create_staff_membership(
                        session, school, owner_user
                    )
                    await _ensure_grant(
                        session, school, owner_membership, roles_by_code["owner"], None
                    )

                    teacher_user = await _get_or_create_user(
                        session, spec["teacher_email"], spec["teacher_name"], dev_password_hash
                    )
                    teacher_membership = await _get_or_create_staff_membership(
                        session, school, teacher_user
                    )
                    await _ensure_grant(
                        session, school, teacher_membership, roles_by_code["teacher"], campus
                    )

                    multi_membership = await _get_or_create_staff_membership(
                        session, school, multi_user
                    )
                    await _ensure_grant(
                        session, school, multi_membership, roles_by_code["teacher"], campus
                    )
        print("Seeded fictional School A and School B successfully.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.run(seed(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(seed())
