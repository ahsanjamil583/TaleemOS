"""Shared school provisioning.

Both registration paths — the Platform Operator creating a school by hand, and
an owner's self-registration being approved — call `provision_school` so the
resulting tenant is byte-for-byte equivalent whichever route produced it.

The owner's credential is passed in already hashed, or not at all. The approval
path passes ``None`` and leaves the account unusable until the owner sets their
own password through an activation token, so a Platform Operator never handles
and never learns an owner's password.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import DEFAULT_ROLE_PERMISSIONS
from app.core.tenancy import set_transaction_school_context
from app.modules.platform.models import Plan, PlatformInvoice, Subscription
from app.modules.tenancy.accounts import refuse_operator
from app.modules.tenancy.models import (
    Campus,
    Membership,
    Role,
    RoleGrant,
    RolePermission,
    School,
    User,
)


@dataclass
class ProvisionedSchool:
    school: School
    subscription: Subscription
    plan: Plan
    owner_user: User
    membership: Membership
    created_owner_user: bool


async def provision_school(
    db: AsyncSession,
    *,
    slug: str,
    name: str,
    locale: str,
    owner_email: str | None,
    owner_name: str,
    owner_password_hash: str | None,
    plan_code: str,
    subscription_status: str,
    actor_user_id: uuid.UUID,
    actor_context: str,
    reuse_existing_user: bool = False,
    owner_phone: str | None = None,
    owner_account_state: str = "active",
    audit_action: str = "school.provisioned",
    audit_metadata: dict | None = None,
) -> ProvisionedSchool:
    """Create a tenant with its default campus, system roles, owner and subscription.

    Must be called inside an open transaction; the caller owns the commit.
    """
    today = date.today()
    normalized_slug = slug.strip().lower()
    normalized_email = owner_email.strip().lower() if owner_email else None
    if normalized_email is None and not owner_phone:
        raise ValueError("An owner needs an email or a phone to sign in with")

    existing_slug = await db.scalar(select(School.id).where(School.slug == normalized_slug))
    if existing_slug is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="School slug exists")

    plan = await db.scalar(select(Plan).where(Plan.code == plan_code, Plan.is_active.is_(True)))
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")

    school = School(
        slug=normalized_slug,
        name=name.strip(),
        status="active",
        timezone="Asia/Karachi",
        locale=locale,
    )
    db.add(school)
    await db.flush()

    db.add(
        Campus(
            school_id=school.id,
            code="MAIN",
            name="Main Campus",
            is_default=True,
            status="active",
        )
    )

    owner_role_id: uuid.UUID | None = None
    for role_code, perms in DEFAULT_ROLE_PERMISSIONS.items():
        role = Role(school_id=school.id, code=role_code, name=role_code.title(), is_system=True)
        db.add(role)
        await db.flush()
        if role_code == "owner":
            owner_role_id = role.id
        for pkey in perms:
            db.add(RolePermission(school_id=school.id, role_id=role.id, permission_key=pkey))

    owner_user = await db.scalar(
        select(User).where(
            User.email == normalized_email
            if normalized_email is not None
            else User.phone == owner_phone
        )
    )
    refuse_operator(owner_user)
    if owner_user is not None and not reuse_existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This owner already has an account; confirm to attach it (reuse_existing_user=true)",
        )

    created_owner_user = owner_user is None
    if owner_user is None:
        owner_user = User(
            email=normalized_email,
            phone=owner_phone,
            full_name=owner_name.strip(),
            account_state=owner_account_state,
            password_hash=owner_password_hash,
        )
        db.add(owner_user)
        await db.flush()

    membership = Membership(
        school_id=school.id,
        user_id=owner_user.id,
        context_type="staff",
        status="active",
    )
    db.add(membership)
    await db.flush()

    if owner_role_id is None:  # pragma: no cover - catalogue always defines owner
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Owner role missing from role catalogue",
        )
    db.add(
        RoleGrant(
            school_id=school.id,
            membership_id=membership.id,
            role_id=owner_role_id,
            campus_id=None,
        )
    )

    trial_end = today + timedelta(days=14) if subscription_status == "trial" else None
    period_end = today + timedelta(days=30) if subscription_status == "active" else None
    sub = Subscription(
        school_id=school.id,
        plan_id=plan.id,
        status=subscription_status,
        trial_ends_on=trial_end,
        current_period_end=period_end,
    )
    db.add(sub)
    await db.flush()

    if subscription_status == "active":
        inv_num = f"SAAS-{today.strftime('%Y%m')}-{secrets.token_hex(3).upper()}"
        db.add(
            PlatformInvoice(
                subscription_id=sub.id,
                school_id=school.id,
                invoice_number=inv_num,
                amount_paisa=plan.monthly_price_paisa,
                currency="PKR",
                status="issued",
                period_start=today,
                period_end=today + timedelta(days=30),
            )
        )

    await set_transaction_school_context(db, school.id, use_runtime_role=False)
    await record_audit_event(
        db,
        school_id=school.id,
        actor_user_id=actor_user_id,
        actor_context=actor_context,
        action=audit_action,
        target_type="school",
        target_id=str(school.id),
        metadata={
            "plan_code": plan.code,
            "status": sub.status,
            "owner_account_created": created_owner_user,
            **(audit_metadata or {}),
        },
    )

    return ProvisionedSchool(
        school=school,
        subscription=sub,
        plan=plan,
        owner_user=owner_user,
        membership=membership,
        created_owner_user=created_owner_user,
    )
