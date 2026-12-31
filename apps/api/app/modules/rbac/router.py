import secrets
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.entitlements import get_school_entitlements, require_module
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.outbox import enqueue_outbox_event
from app.core.policy import (
    PERMISSION_CATALOG,
    TEACHING_ACCESS,
    VALID_PERMISSION_KEYS,
    assert_can_delegate_permissions,
    get_actor_permissions_in_scope,
    has_permission,
    require_permission,
)
from app.core.tenancy import TenantContext, get_tenant_db, set_transaction_school_context
from app.modules.approvals.decisions import takes_part
from app.modules.auth.service import (
    check_db_throttle,
    get_client_ip,
    get_identity_adapter,
    hash_token,
    record_db_attempt,
)
from app.modules.payroll.service import own_staff_ids
from app.modules.registration.delivery import send_message
from app.modules.rbac.schemas import (
    MembershipGrantSummary,
    MembershipGrantsUpdateRequest,
    MenuItemSummary,
    PermissionCatalogItem,
    RoleCreateRequest,
    RolePermissionsUpdateRequest,
    RoleWithPermissions,
    SchoolBrandingSummary,
    SchoolContextResponse,
    StaffInvitationAcceptRequest,
    StaffInvitationAcceptResponse,
    StaffInvitationCreateRequest,
    StaffInvitationCreateResponse,
    StaffInvitationPreview,
    StaffInvitationSummary,
    StaffInvitationTokenRequest,
    StaffMembershipSummary,
)
from app.modules.setup.models import SchoolSetting
from app.modules.tenancy.accounts import refuse_operator, refuse_operator_contact
from app.modules.tenancy.models import (
    Campus,
    Membership,
    Role,
    RoleGrant,
    RolePermission,
    School,
    StaffInvitation,
    User,
)

router = APIRouter(prefix="/schools/{school_id}", tags=["rbac"])


def _validate_permission_keys(keys: list[str]) -> set[str]:
    unique = set(keys)
    unknown = sorted(unique - VALID_PERMISSION_KEYS)
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown permission keys: {', '.join(unknown)}",
        )
    return unique


def _build_menu_items(
    context_type: str, permissions: set[str], enabled_modules: frozenset[str]
) -> list[MenuItemSummary]:
    if context_type == "guardian":
        return [
            MenuItemSummary(key="family", label="Family Portal", path="/family"),
            MenuItemSummary(key="school-context", label="School Context", path="/choose-school"),
        ]

    items: list[MenuItemSummary] = [
        MenuItemSummary(key="school-context", label="School Context", path="/choose-school"),
    ]
    if TEACHING_ACCESS.intersection(permissions):
        items.append(MenuItemSummary(key="teach", label="Teaching Today", path="/teach"))
    if "setup.manage" in permissions:
        items.append(MenuItemSummary(key="timetable", label="Timetable", path="/office/timetable"))
    elif "attendance.submit" in permissions:
        items.append(MenuItemSummary(key="my_timetable", label="My Timetable", path="/my-timetable"))
    if "students.read" in permissions or "students.manage" in permissions:
        items.append(MenuItemSummary(key="students", label="Students", path="/office/students"))
    if "students.manage" in permissions or "setup.manage" in permissions:
        items.append(MenuItemSummary(key="admissions", label="Admissions", path="/office/admissions"))
        items.append(MenuItemSummary(key="imports", label="Roster Import", path="/office/imports"))
    if "guardians.verify" in permissions:
        items.append(MenuItemSummary(key="guardians", label="Guardians", path="/office/guardians"))
    if "setup.manage" in permissions or "guardians.verify" in permissions:
        items.append(
            MenuItemSummary(key="notifications", label="Notifications", path="/office/notifications")
        )
    if "setup.manage" in permissions or "attendance.correct" in permissions:
        items.append(MenuItemSummary(key="pilot", label="Pilot & Support", path="/pilot"))
        items.append(MenuItemSummary(key="approvals", label="Approvals", path="/approvals"))
    # Every staff member reads the calendar and circulars here; only some may write them.
    items.append(MenuItemSummary(key="communications", label="Calendar & Circulars", path="/office/communications"))
    if permissions.intersection(
        {"fees.collect", "fees.refund", "finance.accounts.manage", "finance.funds.add", "finance.transfer"}
    ):
        items.append(MenuItemSummary(key="finance", label="Fees & Finance", path="/office/finance"))
    if "students.manage" in permissions or "setup.manage" in permissions:
        items.append(MenuItemSummary(key="documents", label="Templates & Cards", path="/office/documents"))
    if "attendance.submit" in permissions or "results.approve" in permissions or "setup.manage" in permissions:
        items.append(MenuItemSummary(key="exams", label="Exams & Results", path="/office/exams"))
    if permissions.intersection({
        "students.manage", "guardians.verify", "attendance.submit", "records.export", "fees.collect", "setup.manage"
    }):
        items.append(MenuItemSummary(key="dashboards", label="Dashboards", path="/office/dashboards"))
    if "staff.read" in permissions or "staff.manage" in permissions:
        items.append(MenuItemSummary(key="staff_ops", label="Staff Attendance & Leave", path="/office/staff-ops"))
    if "attendance.submit" in permissions or "setup.manage" in permissions:
        items.append(MenuItemSummary(key="planning", label="Planning & Support", path="/office/planning"))
    if "payroll.read" in permissions:
        items.append(MenuItemSummary(key="payroll", label="Payroll", path="/office/payroll"))
    if "library" in enabled_modules and permissions.intersection({
        "library.read", "library.manage_catalogue", "library.issue", "library.return",
        "library.renew", "library.manage_losses", "library.manage_settings", "library.send_reminders",
        "setup.manage",
    }):
        items.append(MenuItemSummary(key="library", label="Library", path="/office/library"))
    if permissions.intersection({
        "inventory.read", "inventory.manage", "inventory.receive", "inventory.issue",
        "inventory.transfer", "inventory.adjust", "inventory.approve", "inventory.request",
        "setup.manage",
    }):
        items.append(MenuItemSummary(key="inventory", label="Stock & Inventory", path="/office/inventory"))
    if permissions.intersection({
        "assets.read", "assets.manage", "assets.assign", "assets.maintenance",
        "assets.retire", "assets.approve", "setup.manage",
    }):
        items.append(MenuItemSummary(key="assets", label="Assets", path="/office/assets"))
    if "transport" in enabled_modules and permissions.intersection({
        "students.read", "students.manage", "setup.manage",
    }):
        items.append(MenuItemSummary(key="transport", label="Transport", path="/office/transport"))
    if "students.read_sensitive" in permissions or "setup.manage" in permissions:
        items.append(MenuItemSummary(key="conduct", label="Conduct & Wellbeing", path="/office/conduct"))
    if "setup.manage" in permissions:
        items.append(MenuItemSummary(key="rollover", label="Year-End Rollover", path="/office/rollover"))
    if "setup.manage" in permissions or "records.export" in permissions:
        items.append(MenuItemSummary(key="forms_reports", label="Forms & Reports", path="/office/forms-reports"))
    if "audit.read" in permissions:
        items.append(MenuItemSummary(key="audit", label="Audit History", path="/office/audit"))
    if (
        "files.read" in permissions
        or "files.upload" in permissions
        or "records.export" in permissions
        or "setup.manage" in permissions
    ):
        items.append(MenuItemSummary(key="files", label="Files & Exports", path="/office/files"))
    if "attendance.correct" in permissions or "setup.manage" in permissions:
        items.append(MenuItemSummary(key="principal", label="Principal Overview", path="/principal"))
    if "setup.manage" in permissions:
        items.append(MenuItemSummary(key="setup", label="Guided Setup", path="/setup"))
    if "rbac" in enabled_modules and (
        "roles.read" in permissions or "roles.manage" in permissions
    ):
        items.append(MenuItemSummary(key="roles", label="Roles & Access", path="/roles"))
    return items


@router.get("/context", response_model=SchoolContextResponse, operation_id="getSchoolContext")
async def get_school_context(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> SchoolContextResponse:
    session, tenant = tenant_db
    school = await session.scalar(select(School).where(School.id == tenant.school_id))
    assert school is not None
    entitlements = await get_school_entitlements(session, tenant.school_id)

    branding_setting = await session.scalar(
        select(SchoolSetting).where(
            SchoolSetting.school_id == tenant.school_id,
            SchoolSetting.key == "branding_policy",
        )
    )
    branding = (
        SchoolBrandingSummary.model_validate(branding_setting.value)
        if branding_setting is not None
        else SchoolBrandingSummary()
    )

    if tenant.context_type != "staff":
        return SchoolContextResponse(
            school_id=school.id,
            school_slug=school.slug,
            school_name=school.name,
            locale=school.locale,
            branding=branding,
            context_type="guardian",
            subscription_status=entitlements.subscription_status,
            plan_code=entitlements.plan_code,
            trial_ends_on=entitlements.trial_ends_on,
            current_period_end=entitlements.current_period_end,
            grace_period_ends_on=entitlements.grace_period_ends_on,
            expiry_enforced=entitlements.expiry_enforced,
            enabled_modules=sorted(entitlements.enabled_modules),
            plan_modules=sorted(entitlements.plan_modules),
            disabled_by_school=sorted(entitlements.disabled_by_school),
            roles=[],
            permissions=[],
            menu_items=_build_menu_items("guardian", set(), entitlements.enabled_modules),
        )

    today = date.today()
    role_rows = await session.scalars(
        select(Role.code)
        .join(RoleGrant, RoleGrant.role_id == Role.id)
        .where(
            RoleGrant.school_id == tenant.school_id,
            RoleGrant.membership_id == tenant.membership_id,
        )
        .where((RoleGrant.starts_on.is_(None)) | (RoleGrant.starts_on <= today))
        .where((RoleGrant.ends_on.is_(None)) | (RoleGrant.ends_on >= today))
    )
    roles = sorted(set(role_rows.all()))
    permissions = await get_actor_permissions_in_scope(session, tenant)
    school_permissions = await get_actor_permissions_in_scope(session, tenant,require_school_wide=True)
    menu_permissions = permissions if "payroll.read" in school_permissions else permissions - {"payroll.read"}
    menu = _build_menu_items("staff", menu_permissions, entitlements.enabled_modules)
    if not school_permissions.intersection({"students.manage","setup.manage"}):
        menu=[item for item in menu if item.key!="admissions"]
    after = next((i + 1 for i, item in enumerate(menu) if item.key == "teach"), 1)
    if await own_staff_ids(session, tenant):
        # Everyone on the staff list can open their own leave and payslips; no permission is involved.
        menu[after:after] = [
            MenuItemSummary(key="my_leave", label="My Leave", path="/my-leave"),
            MenuItemSummary(key="my_payslips", label="My Payslips", path="/my-payslips"),
        ]
    if not any(item.key == "approvals" for item in menu) and await takes_part(session, tenant, roles):
        menu.append(MenuItemSummary(key="approvals", label="Approvals", path="/approvals"))
    if "setup.manage" not in permissions:
        # Whoever sends the school's messages reads their own on the Notifications page.
        menu.insert(after, MenuItemSummary(key="my_messages", label="My Messages", path="/my-messages"))
    if not any(item.key == "my_forms" for item in menu):
        menu.insert(after, MenuItemSummary(key="my_forms", label="My Forms", path="/my-forms"))

    if "owner" in roles and not any(item.key == "my_subscription" for item in menu):
        menu.append(MenuItemSummary(key="my_subscription", label="My Subscription", path="/my-subscription"))

    return SchoolContextResponse(
        school_id=school.id,
        school_slug=school.slug,
        school_name=school.name,
        locale=school.locale,
        branding=branding,
        context_type="staff",
        subscription_status=entitlements.subscription_status,
        plan_code=entitlements.plan_code,
        trial_ends_on=entitlements.trial_ends_on,
        current_period_end=entitlements.current_period_end,
        grace_period_ends_on=entitlements.grace_period_ends_on,
        expiry_enforced=entitlements.expiry_enforced,
        enabled_modules=sorted(entitlements.enabled_modules),
        plan_modules=sorted(entitlements.plan_modules),
        disabled_by_school=sorted(entitlements.disabled_by_school),
        roles=roles,
        permissions=sorted(permissions),
        menu_items=menu,
        school_permissions=sorted(school_permissions),
    )


@router.get(
    "/permissions",
    response_model=list[PermissionCatalogItem],
    operation_id="listPermissionCatalog",
)
async def list_permission_catalog(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[PermissionCatalogItem]:
    return [
        PermissionCatalogItem(key=p.key, label=p.label, category=p.category)
        for p in PERMISSION_CATALOG
    ]


@router.get("/roles", response_model=list[RoleWithPermissions], operation_id="listSchoolRoles")
async def list_school_roles(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_module("rbac")),
) -> list[RoleWithPermissions]:
    session, tenant = tenant_db
    perms = await get_actor_permissions_in_scope(session, tenant)
    if "roles.read" not in perms and "roles.manage" not in perms:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission denied: roles.read",
        )

    roles = (
        await session.scalars(
            select(Role).where(Role.school_id == tenant.school_id).order_by(Role.code.asc())
        )
    ).all()
    perm_rows = (
        await session.execute(
            select(RolePermission.role_id, RolePermission.permission_key).where(
                RolePermission.school_id == tenant.school_id
            )
        )
    ).all()
    perms_by_role: dict[uuid.UUID, list[str]] = {r.id: [] for r in roles}
    for role_id, perm_key in perm_rows:
        if role_id in perms_by_role:
            perms_by_role[role_id].append(perm_key)

    return [
        RoleWithPermissions(
            id=r.id,
            school_id=r.school_id,
            code=r.code,
            name=r.name,
            is_system=r.is_system,
            permission_keys=sorted(perms_by_role.get(r.id, [])),
        )
        for r in roles
    ]


@router.post(
    "/roles",
    response_model=RoleWithPermissions,
    status_code=status.HTTP_201_CREATED,
    operation_id="createCustomRole",
)
async def create_custom_role(
    body: RoleCreateRequest,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=128
    ),
    _module: tuple[AsyncSession, TenantContext] = Depends(require_module("rbac")),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("roles.manage")),
) -> Response:
    session, tenant = tenant_db
    req_hash = compute_request_hash(body)
    if idempotency_key is not None:
        prior = await check_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="createCustomRole",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if prior is not None:
            return JSONResponse(status_code=prior.response_status, content=prior.response_body)

    requested_perms = _validate_permission_keys(body.permission_keys)
    actor_perms = await get_actor_permissions_in_scope(session, tenant)
    assert_can_delegate_permissions(
        actor_permissions=actor_perms,
        requested_permissions=requested_perms,
    )

    existing = await session.scalar(
        select(Role.id).where(Role.school_id == tenant.school_id, Role.code == body.code)
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Role code already exists in this school",
        )

    role = Role(
        school_id=tenant.school_id,
        code=body.code,
        name=body.name.strip(),
        is_system=False,
    )
    session.add(role)
    await session.flush()

    for perm_key in sorted(requested_perms):
        session.add(
            RolePermission(
                school_id=tenant.school_id,
                role_id=role.id,
                permission_key=perm_key,
            )
        )

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="role.created",
        target_type="role",
        target_id=str(role.id),
        metadata={"code": role.code, "permission_keys": sorted(requested_perms)},
    )
    await enqueue_outbox_event(
        session,
        school_id=tenant.school_id,
        event_type="role.created",
        aggregate_type="role",
        aggregate_id=str(role.id),
        payload={"role_id": str(role.id), "code": role.code},
    )

    response_obj = RoleWithPermissions(
        id=role.id,
        school_id=role.school_id,
        code=role.code,
        name=role.name,
        is_system=role.is_system,
        permission_keys=sorted(requested_perms),
    )
    response_payload = response_obj.model_dump(mode="json")
    if idempotency_key is not None:
        await store_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="createCustomRole",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=status.HTTP_201_CREATED,
            response_body=response_payload,
        )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=response_payload)


@router.put(
    "/roles/{role_id}/permissions",
    response_model=RoleWithPermissions,
    operation_id="updateRolePermissions",
)
async def update_role_permissions(
    role_id: uuid.UUID,
    body: RolePermissionsUpdateRequest,
    _module: tuple[AsyncSession, TenantContext] = Depends(require_module("rbac")),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("roles.manage")),
) -> RoleWithPermissions:
    session, tenant = tenant_db
    role = await session.scalar(
        select(Role).where(Role.school_id == tenant.school_id, Role.id == role_id)
    )
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")
    if role.code == "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner system role permissions cannot be modified",
        )

    requested_perms = _validate_permission_keys(body.permission_keys)
    actor_perms = await get_actor_permissions_in_scope(session, tenant)
    assert_can_delegate_permissions(
        actor_permissions=actor_perms,
        requested_permissions=requested_perms,
    )

    await session.execute(
        delete(RolePermission).where(
            RolePermission.school_id == tenant.school_id,
            RolePermission.role_id == role.id,
        )
    )
    for perm_key in sorted(requested_perms):
        session.add(
            RolePermission(
                school_id=tenant.school_id,
                role_id=role.id,
                permission_key=perm_key,
            )
        )

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="role.permissions_updated",
        target_type="role",
        target_id=str(role.id),
        metadata={"code": role.code, "permission_keys": sorted(requested_perms)},
    )

    return RoleWithPermissions(
        id=role.id,
        school_id=role.school_id,
        code=role.code,
        name=role.name,
        is_system=role.is_system,
        permission_keys=sorted(requested_perms),
    )


@router.get(
    "/memberships",
    response_model=list[StaffMembershipSummary],
    operation_id="listSchoolMemberships",
)
async def list_school_memberships(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[StaffMembershipSummary]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "roles.read")
        or await has_permission(session, tenant, "roles.manage")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission denied: roles.read",
        )

    rows = (
        await session.execute(
            select(Membership, User)
            .join(User, User.id == Membership.user_id)
            .where(Membership.school_id == tenant.school_id)
            .order_by(User.full_name.asc())
        )
    ).all()

    grant_rows = (
        await session.execute(
            select(RoleGrant, Role)
            .join(Role, Role.id == RoleGrant.role_id)
            .where(RoleGrant.school_id == tenant.school_id)
        )
    ).all()
    grants_by_membership: dict[uuid.UUID, list[MembershipGrantSummary]] = {}
    for grant, role in grant_rows:
        grants_by_membership.setdefault(grant.membership_id, []).append(
            MembershipGrantSummary(
                id=grant.id,
                role_id=role.id,
                role_code=role.code,
                role_name=role.name,
                campus_id=grant.campus_id,
                starts_on=grant.starts_on,
                ends_on=grant.ends_on,
            )
        )

    return [
        StaffMembershipSummary(
            membership_id=membership.id,
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            context_type=membership.context_type,  # type: ignore[arg-type]
            status=membership.status,
            grants=grants_by_membership.get(membership.id, []),
        )
        for membership, user in rows
    ]


@router.put(
    "/memberships/{membership_id}/grants",
    response_model=list[MembershipGrantSummary],
    operation_id="replaceMembershipGrants",
)
async def replace_membership_grants(
    membership_id: uuid.UUID,
    body: MembershipGrantsUpdateRequest,
    _module: tuple[AsyncSession, TenantContext] = Depends(require_module("rbac")),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("roles.manage")),
) -> list[MembershipGrantSummary]:
    session, tenant = tenant_db
    target_membership = await session.scalar(
        select(Membership).where(
            Membership.school_id == tenant.school_id,
            Membership.id == membership_id,
        )
    )
    if target_membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found")
    if target_membership.context_type != "staff":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Staff role grants cannot be assigned to a guardian membership",
        )

    # Protect school owner memberships from unauthorized modification or wiping
    target_has_owner = (
        await session.scalar(
            select(RoleGrant.id)
            .join(Role, Role.id == RoleGrant.role_id)
            .where(
                RoleGrant.school_id == tenant.school_id,
                RoleGrant.membership_id == target_membership.id,
                Role.code == "owner",
            )
            .limit(1)
        )
    ) is not None
    actor_has_owner = (
        await session.scalar(
            select(RoleGrant.id)
            .join(Role, Role.id == RoleGrant.role_id)
            .where(
                RoleGrant.school_id == tenant.school_id,
                RoleGrant.membership_id == tenant.membership_id,
                RoleGrant.campus_id.is_(None),
                Role.code == "owner",
            )
            .limit(1)
        )
    ) is not None
    if target_has_owner and not actor_has_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a school owner can modify an owner's role grants.",
        )

    role_ids = {g.role_id for g in body.grants}
    roles_by_id: dict[uuid.UUID, Role] = {}
    role_perms_by_id: dict[uuid.UUID, set[str]] = {}
    if role_ids:
        role_rows = (
            await session.scalars(
                select(Role).where(Role.school_id == tenant.school_id, Role.id.in_(role_ids))
            )
        ).all()
        roles_by_id = {r.id: r for r in role_rows}
        if len(roles_by_id) != len(role_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more roles were not found in this school",
            )
        perm_rows = (
            await session.execute(
                select(RolePermission.role_id, RolePermission.permission_key).where(
                    RolePermission.school_id == tenant.school_id,
                    RolePermission.role_id.in_(role_ids),
                )
            )
        ).all()
        for rid, pkey in perm_rows:
            role_perms_by_id.setdefault(rid, set()).add(pkey)

    campus_ids = {g.campus_id for g in body.grants if g.campus_id is not None}
    if campus_ids:
        found_campuses = set(
            (
                await session.scalars(
                    select(Campus.id).where(
                        Campus.school_id == tenant.school_id,
                        Campus.id.in_(campus_ids),
                    )
                )
            ).all()
        )
        if found_campuses != campus_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more campuses were not found in this school",
            )

    # Verify delegation authority independently for each requested grant scope
    for grant in body.grants:
        actor_perms_in_scope = await get_actor_permissions_in_scope(
            session,
            tenant,
            campus_id=grant.campus_id,
            require_school_wide=grant.campus_id is None,
        )
        assert_can_delegate_permissions(
            actor_permissions=actor_perms_in_scope,
            requested_permissions=role_perms_by_id.get(grant.role_id, set()),
        )

    # Prevent removing the last school-wide owner grant
    if target_has_owner:
        keeps_owner = any(
            roles_by_id.get(g.role_id) is not None
            and roles_by_id[g.role_id].code == "owner"
            and g.campus_id is None
            for g in body.grants
        )
        if not keeps_owner:
            other_owner_count = int(
                await session.scalar(
                    select(func.count(RoleGrant.id))
                    .join(Role, Role.id == RoleGrant.role_id)
                    .where(
                        RoleGrant.school_id == tenant.school_id,
                        RoleGrant.membership_id != target_membership.id,
                        RoleGrant.campus_id.is_(None),
                        Role.code == "owner",
                    )
                )
                or 0
            )
            if other_owner_count == 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot remove the last school-wide owner role grant.",
                )

    await session.execute(
        delete(RoleGrant).where(
            RoleGrant.school_id == tenant.school_id,
            RoleGrant.membership_id == target_membership.id,
        )
    )

    created: list[MembershipGrantSummary] = []
    for grant in body.grants:
        row = RoleGrant(
            school_id=tenant.school_id,
            membership_id=target_membership.id,
            role_id=grant.role_id,
            campus_id=grant.campus_id,
            starts_on=grant.starts_on,
            ends_on=grant.ends_on,
        )
        session.add(row)
        await session.flush()
        role = roles_by_id[grant.role_id]
        created.append(
            MembershipGrantSummary(
                id=row.id,
                role_id=role.id,
                role_code=role.code,
                role_name=role.name,
                campus_id=row.campus_id,
                starts_on=row.starts_on,
                ends_on=row.ends_on,
            )
        )
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="membership.grants_replaced",
        target_type="membership",
        target_id=str(target_membership.id),
        metadata={"grant_count": len(created), "role_codes": [c.role_code for c in created]},
    )
    return created


staff_invite_public_router = APIRouter(tags=["staff-invitations"])


@router.get(
    "/staff-invitations",
    response_model=list[StaffInvitationSummary],
    operation_id="listStaffInvitations",
)
async def list_staff_invitations(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
) -> list[StaffInvitationSummary]:
    session, tenant = tenant_db
    rows = (
        await session.execute(
            select(StaffInvitation, Role)
            .join(Role, Role.id == StaffInvitation.role_id)
            .where(StaffInvitation.school_id == tenant.school_id)
            .order_by(StaffInvitation.created_at.desc())
        )
    ).all()
    return [
        StaffInvitationSummary(
            id=inv.id,
            school_id=inv.school_id,
            email=inv.email,
            full_name=inv.full_name,
            role_id=role.id,
            role_code=role.code,
            role_name=role.name,
            campus_id=inv.campus_id,
            expires_at=inv.expires_at,
            redeemed_at=inv.redeemed_at,
            revoked_at=inv.revoked_at,
            created_at=inv.created_at,
        )
        for inv, role in rows
    ]


@router.post(
    "/staff-invitations",
    response_model=StaffInvitationCreateResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createStaffInvitation",
)
async def create_staff_invitation(
    body: StaffInvitationCreateRequest,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
) -> StaffInvitationCreateResponse:
    session, tenant = tenant_db
    role = await session.scalar(
        select(Role).where(Role.school_id == tenant.school_id, Role.id == body.role_id)
    )
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    if body.campus_id is not None:
        campus = await session.scalar(
            select(Campus).where(Campus.school_id == tenant.school_id, Campus.id == body.campus_id)
        )
        if campus is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campus not found")

    # Enforce delegation authority so staff cannot invite someone with higher privileges (e.g. Owner)
    requested_perms = set(
        (
            await session.scalars(
                select(RolePermission.permission_key).where(
                    RolePermission.school_id == tenant.school_id,
                    RolePermission.role_id == role.id,
                )
            )
        ).all()
    )
    actor_perms_in_scope = await get_actor_permissions_in_scope(
        session,
        tenant,
        campus_id=body.campus_id,
        require_school_wide=body.campus_id is None,
    )
    assert_can_delegate_permissions(
        actor_permissions=actor_perms_in_scope,
        requested_permissions=requested_perms,
    )
    if role.code == "owner":
        actor_has_owner = (
            await session.scalar(
                select(RoleGrant.id)
                .join(Role, Role.id == RoleGrant.role_id)
                .where(
                    RoleGrant.school_id == tenant.school_id,
                    RoleGrant.membership_id == tenant.membership_id,
                    RoleGrant.campus_id.is_(None),
                    Role.code == "owner",
                )
                .limit(1)
            )
        ) is not None
        if not actor_has_owner:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only a school owner can invite another owner.",
            )

    email = body.email.strip().lower()
    await refuse_operator_contact(session, "email", email)

    now = datetime.now(timezone.utc)
    # Inviting again replaces the earlier link, so a lost one can be sent again.
    await session.execute(
        update(StaffInvitation)
        .where(
            StaffInvitation.school_id == tenant.school_id,
            StaffInvitation.email == email,
            StaffInvitation.role_id == role.id,
            StaffInvitation.campus_id.is_not_distinct_from(body.campus_id),
            StaffInvitation.redeemed_at.is_(None),
            StaffInvitation.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    raw_token = secrets.token_urlsafe(32)
    inv = StaffInvitation(
        school_id=tenant.school_id,
        token_hash=hash_token(raw_token),
        email=email,
        full_name=body.full_name.strip(),
        role_id=role.id,
        campus_id=body.campus_id,
        section_id=body.section_id,
        subject_id=body.subject_id,
        invited_by_user_id=tenant.user_id,
        expires_at=now + timedelta(days=7),
    )
    session.add(inv)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="staff_invitation.created",
        target_type="staff_invitation",
        target_id=str(inv.id),
        metadata={"email": inv.email, "role_code": role.code},
    )
    school_name = await session.scalar(select(School.name).where(School.id == tenant.school_id))
    await session.commit()

    # Sent after the commit, so no lock is held while the mail server answers.
    # The token sits in the fragment so it never reaches a server log.
    settings = request.app.state.settings
    url = f"{settings.public_app_url.rstrip('/')}/staff-invite#token={raw_token}"
    outcome = await send_message(
        settings,
        channel="email",
        destination=email,
        event_type="staff.invitation",
        data={
            "school_name": school_name,
            "full_name": inv.full_name,
            "role_name": role.name,
            "invite_url": url,
            "expires_at": inv.expires_at.isoformat(),
        },
    )
    return StaffInvitationCreateResponse(
        invitation=StaffInvitationSummary(
            id=inv.id,
            school_id=inv.school_id,
            email=inv.email,
            full_name=inv.full_name,
            role_id=role.id,
            role_code=role.code,
            role_name=role.name,
            campus_id=inv.campus_id,
            expires_at=inv.expires_at,
            redeemed_at=inv.redeemed_at,
            revoked_at=inv.revoked_at,
            created_at=inv.created_at,
        ),
        email_sent=outcome == "sent",
        invite_url=None if outcome == "sent" else url,
    )


@router.post(
    "/staff-invitations/{invitation_id}/revoke",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="revokeStaffInvitation",
)
async def revoke_staff_invitation(
    invitation_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
) -> Response:
    session, tenant = tenant_db
    inv = await session.scalar(
        select(StaffInvitation).where(
            StaffInvitation.school_id == tenant.school_id,
            StaffInvitation.id == invitation_id,
        )
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    if inv.redeemed_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invitation already redeemed")
    inv.revoked_at = datetime.now(timezone.utc)
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="staff_invitation.revoked",
        target_type="staff_invitation",
        target_id=str(inv.id),
        scope_campus_id=inv.campus_id,
        metadata={"email": inv.email, "role_id": str(inv.role_id)},
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _load_open_staff_invitation(
    db: AsyncSession, request: Request, token: str
) -> tuple[StaffInvitation, School, Role, User | None]:
    """The invitation behind a staff link, counting wrong guesses."""
    bucket = f"staff_invite_ip:{get_client_ip(request)}"
    await check_db_throttle(db, bucket, max_attempts=20)
    # Locked, so one link cannot be used twice at the same moment.
    inv = await db.scalar(
        select(StaffInvitation)
        .where(
            StaffInvitation.token_hash == hash_token(token.strip()),
            StaffInvitation.redeemed_at.is_(None),
            StaffInvitation.revoked_at.is_(None),
            StaffInvitation.expires_at > datetime.now(timezone.utc),
        )
        .with_for_update()
    )
    if inv is None:
        await record_db_attempt(db, bucket)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This invite is wrong, already used or expired. Ask the school for a new one",
        )

    await set_transaction_school_context(db, inv.school_id, use_runtime_role=False)
    school = await db.scalar(
        select(School).where(School.id == inv.school_id, School.status == "active")
    )
    role = await db.scalar(select(Role).where(Role.id == inv.role_id))
    if school is None or role is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This invite cannot be used now. Ask the school for help",
        )

    user = await db.scalar(select(User).where(User.email == inv.email))
    refuse_operator(user)
    if user is None:
        return inv, school, role, None
    if user.account_state == "invited":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email has an account that is not activated yet. "
            "Open its activation email first, then use this invite again",
        )
    # The staff import makes accounts without a password. Only the school that
    # made one may let its holder choose the first password.
    elsewhere = not user.password_hash and await db.scalar(
        select(Membership.id)
        .where(Membership.user_id == user.id, Membership.school_id != inv.school_id)
        .limit(1)
    )
    if user.account_state != "active" or elsewhere:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email belongs to an account that cannot accept the invite. "
            "Ask the school to use another email",
        )
    return inv, school, role, user


@staff_invite_public_router.post(
    "/staff-invitations/preview",
    response_model=StaffInvitationPreview,
    operation_id="previewStaffInvitation",
)
async def preview_staff_invitation(
    body: StaffInvitationTokenRequest, request: Request
) -> StaffInvitationPreview:
    """Tell the holder of a valid link who it is for. Changes nothing."""
    async with request.app.state.db_session_factory() as db:
        inv, school, role, user = await _load_open_staff_invitation(db, request, body.token)
        return StaffInvitationPreview(
            school_name=school.name,
            full_name=inv.full_name,
            role_name=role.name,
            login_identifier=inv.email,
            has_account=user is not None and bool(user.password_hash),
        )


@staff_invite_public_router.post(
    "/staff-invitations/accept",
    response_model=StaffInvitationAcceptResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="acceptStaffInvitation",
)
async def accept_staff_invitation(
    body: StaffInvitationAcceptRequest, request: Request
) -> StaffInvitationAcceptResponse:
    """Create the person's account, or join the one they have, and give the role.

    Opens no session: they then sign in through the normal sign-in.
    """
    adapter = get_identity_adapter(request.app.state.settings)
    now = datetime.now(timezone.utc)
    async with request.app.state.db_session_factory() as db:
        inv, school, role, user = await _load_open_staff_invitation(db, request, body.token)
        if user is None:
            user = User(
                email=inv.email,
                full_name=inv.full_name,
                password_hash=adapter.hash_password(body.password),
                account_state="active",
                email_verified_at=now,
            )
            db.add(user)
            try:
                await db.flush()
            except IntegrityError as exc:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account was just created for this email. Open the invite again",
                ) from exc
        elif not user.password_hash:
            user.password_hash = adapter.hash_password(body.password)
        else:
            bucket = f"staff_invite_user:{user.id}"
            await check_db_throttle(db, bucket)
            if not adapter.verify_password(body.password, user.password_hash):
                await record_db_attempt(db, bucket)
                await db.commit()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="That is not the current password of this account",
                )

        membership = await db.scalar(
            select(Membership).where(
                Membership.school_id == inv.school_id,
                Membership.user_id == user.id,
                Membership.context_type == "staff",
            )
        )
        if membership is None:
            membership = Membership(
                school_id=inv.school_id,
                user_id=user.id,
                context_type="staff",
                status="active",
            )
            db.add(membership)
            await db.flush()
        else:
            membership.status = "active"

        existing_grant = await db.scalar(
            select(RoleGrant).where(
                RoleGrant.school_id == inv.school_id,
                RoleGrant.membership_id == membership.id,
                RoleGrant.role_id == role.id,
                RoleGrant.campus_id == inv.campus_id,
            )
        )
        if existing_grant is None:
            db.add(
                RoleGrant(
                    school_id=inv.school_id,
                    membership_id=membership.id,
                    role_id=role.id,
                    campus_id=inv.campus_id,
                    section_id=inv.section_id,
                    subject_id=inv.subject_id,
                )
            )

        inv.redeemed_at = now
        inv.redeemed_by_user_id = user.id
        await db.flush()

        await record_audit_event(
            db,
            school_id=inv.school_id,
            actor_user_id=user.id,
            actor_context="staff",
            action="staff_invitation.redeemed",
            target_type="staff_invitation",
            target_id=str(inv.id),
            metadata={"role_code": role.code, "email": inv.email},
        )
        await db.commit()

        return StaffInvitationAcceptResponse(
            school_id=school.id,
            school_name=school.name,
            login_identifier=inv.email,
            role_code=role.code,
        )
