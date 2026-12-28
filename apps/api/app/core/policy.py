import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from fastapi import Request, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, RolePermission, User
from app.core.entitlements import get_school_entitlements


@dataclass(frozen=True)
class PermissionSpec:
    key: str
    label: str
    category: str


PERMISSION_CATALOG: tuple[PermissionSpec, ...] = (
    PermissionSpec("campuses.read", "View school campuses", "School"),
    PermissionSpec("setup.manage", "Configure academic structure, calendars, and settings", "School"),
    PermissionSpec("staff.read", "View staff directory and teaching assignments", "Staff"),
    PermissionSpec("staff.manage", "Manage staff profiles and teaching assignments", "Staff"),
    PermissionSpec("students.read", "Search and view basic student profiles", "Students"),
    PermissionSpec("students.read_sensitive", "View restricted emergency and medical notes", "Students"),
    PermissionSpec("students.manage", "Create and update students and enrolments", "Students"),
    PermissionSpec("roles.read", "View roles and permissions", "Access"),
    PermissionSpec("roles.manage", "Create roles and assign scoped grants", "Access"),
    PermissionSpec("attendance.submit", "Submit class attendance", "Attendance"),
    PermissionSpec("attendance.correct", "Correct submitted attendance", "Attendance"),
    PermissionSpec("results.approve", "Approve and publish exam results", "Academics"),
    PermissionSpec("fees.collect", "Record fee collections", "Finance"),
    PermissionSpec("fees.refund", "Approve fee refunds and reversals", "Finance"),
    PermissionSpec("payroll.read", "View staff payroll records", "Finance"),
    PermissionSpec("guardians.verify", "Verify guardian-student links", "Office"),
    PermissionSpec("records.export", "Export school registers and reports", "Compliance"),
    PermissionSpec("files.upload", "Upload private school files", "Compliance"),
    PermissionSpec("files.read", "Download private school files", "Compliance"),
    PermissionSpec("audit.read", "View school audit history", "Compliance"),
)

VALID_PERMISSION_KEYS: frozenset[str] = frozenset(p.key for p in PERMISSION_CATALOG)

DEFAULT_ROLE_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "owner": tuple(p.key for p in PERMISSION_CATALOG),
    "principal": (
        "campuses.read",
        "setup.manage",
        "staff.read",
        "staff.manage",
        "students.read",
        "students.read_sensitive",
        "students.manage",
        "roles.read",
        "roles.manage",
        "attendance.submit",
        "attendance.correct",
        "results.approve",
        "guardians.verify",
        "records.export",
        "files.upload",
        "files.read",
        "audit.read",
    ),
    "teacher": ("campuses.read", "students.read", "attendance.submit"),
    "receptionist": (
        "campuses.read",
        "students.read",
        "students.read_sensitive",
        "students.manage",
        "guardians.verify",
    ),
    "accountant": ("campuses.read", "fees.collect", "fees.refund", "payroll.read", "records.export"),
}


async def get_actor_permissions_in_scope(
    session: AsyncSession,
    tenant: TenantContext,
    *,
    campus_id: uuid.UUID | None = None,
    require_school_wide: bool = False,
) -> set[str]:
    """Return effective permissions for `tenant` where each grant satisfies its own scope.

    Guardian contexts never inherit staff permissions.
    A grant on Campus A never expands access on Campus B or school-wide.
    """
    if tenant.context_type != "staff":
        return set()

    today = date.today()
    rows = await session.execute(
        select(RoleGrant.campus_id, RolePermission.permission_key,RoleGrant.section_id,RoleGrant.subject_id)
        .join(Role, Role.id == RoleGrant.role_id)
        .join(RolePermission, RolePermission.role_id == Role.id)
        .where(
            RoleGrant.school_id == tenant.school_id,
            RoleGrant.membership_id == tenant.membership_id,
            Role.school_id == tenant.school_id,
            RolePermission.school_id == tenant.school_id,
        )
        .where((RoleGrant.starts_on.is_(None)) | (RoleGrant.starts_on <= today))
        .where((RoleGrant.ends_on.is_(None)) | (RoleGrant.ends_on >= today))
    )

    allowed: set[str] = set()
    for grant_campus_id, perm_key, section, subject in rows.all():
        if require_school_wide:
            if grant_campus_id is None and section is None and subject is None:
                allowed.add(perm_key)
        elif campus_id is not None:
            if grant_campus_id is None or grant_campus_id == campus_id:
                allowed.add(perm_key)
        else:
            # Any active staff grant qualifies for general non-campus-specific check
            allowed.add(perm_key)
    return allowed


async def has_permission(
    session: AsyncSession,
    tenant: TenantContext,
    action: str,
    *,
    campus_id: uuid.UUID | None = None,
    require_school_wide: bool = False,
) -> bool:
    perms = await get_actor_permissions_in_scope(
        session,
        tenant,
        campus_id=campus_id,
        require_school_wide=require_school_wide,
    )
    return action in perms


async def campuses_in_scope(session: AsyncSession, tenant: TenantContext, action: str) -> set[uuid.UUID] | None:
    """The campuses where this person holds `action`. None means the whole school."""
    if await has_permission(session, tenant, action, require_school_wide=True):
        return None
    return {
        campus
        for campus in await session.scalars(select(Campus.id).where(Campus.school_id == tenant.school_id))
        if await has_permission(session, tenant, action, campus_id=campus)
    }


def assert_can_delegate_permissions(
    *,
    actor_permissions: set[str],
    requested_permissions: set[str],
) -> None:
    """Prevent privilege escalation: an actor can only delegate permissions they hold."""
    if "roles.manage" not in actor_permissions:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing roles.manage permission in target scope",
        )
    disallowed = sorted(requested_permissions - actor_permissions)
    if disallowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Cannot delegate permissions you do not hold: {', '.join(disallowed)}",
        )


def require_permission(action: str) -> Callable:
    """FastAPI dependency enforcing an active staff permission in the current school/campus."""

    async def _dependency(
        request: Request,
        tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
    ) -> tuple[AsyncSession, TenantContext]:
        session, tenant = tenant_db
        raw_campus = request.path_params.get("campus_id") or request.query_params.get("campus_id")
        campus_id: uuid.UUID | None = None
        if raw_campus:
            try:
                campus_id = uuid.UUID(str(raw_campus))
            except ValueError:
                campus_id = None
        if not await has_permission(session, tenant, action, campus_id=campus_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {action}",
            )
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            await writable(session, tenant.school_id)
        return session, tenant

    return _dependency


def school_grants(permissions: tuple[str, ...]):
    today = date.today()
    return (select(Membership.id, User.full_name)
            .join(User, User.id == Membership.user_id)
            .join(RoleGrant, RoleGrant.membership_id == Membership.id)
            .join(RolePermission, RolePermission.role_id == RoleGrant.role_id)
            .where(Membership.status == "active", Membership.context_type == "staff",
                   User.account_state == "active", RolePermission.permission_key.in_(permissions),
                   RoleGrant.campus_id.is_(None), RoleGrant.section_id.is_(None),
                   RoleGrant.subject_id.is_(None),
                   RoleGrant.starts_on.is_(None) | (RoleGrant.starts_on <= today),
                   RoleGrant.ends_on.is_(None) | (RoleGrant.ends_on >= today)).distinct())


async def can_write(db, school_id) -> bool:
    from app.modules.tenancy.models import School

    school_status = await db.scalar(select(School.status).where(School.id == school_id))
    return school_status not in {"suspended", "cancelled"} and (
        await get_school_entitlements(db, school_id)
    ).subscription_status not in {"suspended", "cancelled"}


async def writable(db, school_id):
    if not await can_write(db, school_id):
        raise HTTPException(403, "School is read-only")


def require_school_permission(*permissions: str):
    async def check(request: Request, pair=Depends(get_tenant_db)):
        db, tenant = pair
        active = request.state
        if (active.active_school_id != tenant.school_id or active.active_context_type != "staff"
                or not await db.scalar(school_grants(permissions).where(
                    Membership.school_id == tenant.school_id, Membership.id == tenant.membership_id))):
            raise HTTPException(403, "Active staff context and school-wide permission required: " + " or ".join(permissions))
        if request.method != "GET":
            await writable(db, tenant.school_id)
        return pair
    return check
