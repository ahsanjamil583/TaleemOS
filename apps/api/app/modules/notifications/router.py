import uuid

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.guardians.models import Guardian
from app.modules.notifications.models import (
    ConsentHistory,
    GuardianPreference,
    MessageTemplate,
    NotificationDelivery,
    ProviderCallbackEvent,
)
from app.modules.notifications.schemas import (
    ConsentHistoryItem,
    DeliveryReconcileRequest,
    DispatchBatchResponse,
    GuardianPreferenceSummary,
    GuardianPreferenceUpdateRequest,
    MessageTemplateSummary,
    MessageTemplateUpsertRequest,
    NotificationDeliverySummary,
    SandboxCallbackRequest,
    SandboxCallbackResponse,
    TemplatePreviewRequest,
    TemplatePreviewResponse,
)
from app.modules.notifications.service import (
    dispatch_pending_attendance_events,
    extract_placeholders,
    is_within_quiet_hours,
    render_safe_text,
    resolve_eligible_channel,
    validate_template_placeholders,
    verify_callback_signature,
)
from app.modules.setup.models import SchoolSetting
from app.modules.setup.schemas import NotificationPolicyValue
from app.modules.tenancy.models import School

router = APIRouter(prefix="/schools/{school_id}", tags=["notifications"])


async def _load_notification_policy(
    session: AsyncSession, school_id: uuid.UUID
) -> NotificationPolicyValue:
    setting = await session.scalar(
        select(SchoolSetting).where(
            SchoolSetting.school_id == school_id,
            SchoolSetting.key == "notification_policy",
        )
    )
    if setting is None:
        return NotificationPolicyValue()
    return NotificationPolicyValue.model_validate(setting.value)


async def _require_template_manage(session: AsyncSession, tenant: TenantContext) -> None:
    if not (
        await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "guardians.verify")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: setup.manage"
        )


async def _require_guardian_pref_access(
    session: AsyncSession, tenant: TenantContext, guardian_id: uuid.UUID
) -> Guardian:
    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == tenant.school_id, Guardian.id == guardian_id
        )
    )
    if guardian is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian not found")

    if guardian.user_id == tenant.user_id:
        return guardian
    if await has_permission(session, tenant, "guardians.verify") or await has_permission(
        session, tenant, "setup.manage"
    ):
        return guardian

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: guardians.verify"
    )


@router.get(
    "/notification-templates",
    response_model=list[MessageTemplateSummary],
    operation_id="listMessageTemplates",
)
async def list_message_templates(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[MessageTemplateSummary]:
    session, tenant = tenant_db
    await _require_template_manage(session, tenant)
    rows = (
        await session.scalars(
            select(MessageTemplate)
            .where(MessageTemplate.school_id == tenant.school_id)
            .order_by(MessageTemplate.template_key.asc(), MessageTemplate.locale.asc())
        )
    ).all()
    return [MessageTemplateSummary.model_validate(r) for r in rows]


@router.post(
    "/notification-templates",
    response_model=MessageTemplateSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="upsertMessageTemplate",
)
async def upsert_message_template(
    body: MessageTemplateUpsertRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> MessageTemplateSummary:
    session, tenant = tenant_db
    await _require_template_manage(session, tenant)

    existing = await session.scalar(
        select(MessageTemplate).where(
            MessageTemplate.school_id == tenant.school_id,
            MessageTemplate.template_key == body.template_key.strip(),
            MessageTemplate.locale == body.locale,
            MessageTemplate.channel == body.channel,
        )
    )
    if existing is None:
        tpl = MessageTemplate(
            school_id=tenant.school_id,
            template_key=body.template_key.strip(),
            locale=body.locale,
            channel=body.channel,
            subject=body.subject.strip() if body.subject else None,
            body=body.body,
            required_placeholders=list(body.required_placeholders),
            conceal_sensitive=body.conceal_sensitive,
            status="draft",
            version=1,
            updated_by_user_id=tenant.user_id,
        )
        session.add(tpl)
    else:
        tpl = existing
        tpl.subject = body.subject.strip() if body.subject else None
        tpl.body = body.body
        tpl.required_placeholders = list(body.required_placeholders)
        tpl.conceal_sensitive = body.conceal_sensitive
        tpl.status = "draft"
        tpl.version += 1
        tpl.updated_by_user_id = tenant.user_id

    await session.flush()
    return MessageTemplateSummary.model_validate(tpl)


@router.post(
    "/notification-templates/{template_id}/publish",
    response_model=MessageTemplateSummary,
    operation_id="publishMessageTemplate",
)
async def publish_message_template(
    template_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> MessageTemplateSummary:
    session, tenant = tenant_db
    await _require_template_manage(session, tenant)

    tpl = await session.scalar(
        select(MessageTemplate).where(
            MessageTemplate.school_id == tenant.school_id,
            MessageTemplate.id == template_id,
        )
    )
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")

    errors = validate_template_placeholders(tpl.subject, tpl.body, list(tpl.required_placeholders))
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="; ".join(errors),
        )

    tpl.status = "published"
    tpl.updated_by_user_id = tenant.user_id
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="notification_template.published",
        target_type="message_template",
        target_id=str(tpl.id),
        metadata={"template_key": tpl.template_key, "locale": tpl.locale, "version": tpl.version},
    )
    return MessageTemplateSummary.model_validate(tpl)


@router.post(
    "/notification-templates/{template_id}/preview",
    response_model=TemplatePreviewResponse,
    operation_id="previewMessageTemplate",
)
async def preview_message_template(
    template_id: uuid.UUID,
    body: TemplatePreviewRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> TemplatePreviewResponse:
    session, tenant = tenant_db
    await _require_template_manage(session, tenant)

    tpl = await session.scalar(
        select(MessageTemplate).where(
            MessageTemplate.school_id == tenant.school_id,
            MessageTemplate.id == template_id,
        )
    )
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")

    errors = validate_template_placeholders(tpl.subject, tpl.body, list(tpl.required_placeholders))
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="; ".join(errors),
        )

    used_vars = extract_placeholders(tpl.subject) | extract_placeholders(tpl.body)
    missing_values = sorted(used_vars - set(body.variables.keys()))
    if missing_values:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Missing preview variable values: {', '.join(missing_values)}",
        )

    school = await session.scalar(select(School).where(School.id == tenant.school_id))
    assert school is not None
    policy = await _load_notification_policy(session, tenant.school_id)

    prefs: GuardianPreference | None = None
    if body.guardian_id is not None:
        prefs = await session.scalar(
            select(GuardianPreference).where(
                GuardianPreference.school_id == tenant.school_id,
                GuardianPreference.guardian_id == body.guardian_id,
            )
        )

    eligible_channel, suppression_reason = resolve_eligible_channel(prefs, policy, tpl.channel)
    in_quiet = is_within_quiet_hours(
        policy, timezone_name=school.timezone, override_hhmm=body.check_time_hhmm
    )
    if eligible_channel is not None and in_quiet:
        suppression_reason = "quiet_hours"

    conceal = tpl.conceal_sensitive or policy.conceal_sensitive_on_shared_devices
    rendered_subject = (
        render_safe_text(tpl.subject, body.variables, locale=tpl.locale, conceal_sensitive=conceal)
        if tpl.subject
        else None
    )
    rendered_body = render_safe_text(
        tpl.body, body.variables, locale=tpl.locale, conceal_sensitive=conceal
    )

    return TemplatePreviewResponse(
        template_id=tpl.id,
        template_key=tpl.template_key,
        locale=tpl.locale,  # type: ignore[arg-type]
        channel=tpl.channel,  # type: ignore[arg-type]
        eligible_channel=eligible_channel,  # type: ignore[arg-type]
        dispatch_allowed=eligible_channel is not None and not in_quiet,
        suppression_reason=suppression_reason,
        in_quiet_hours=in_quiet,
        simulated_recipient=body.simulated_recipient,
        rendered_subject=rendered_subject,
        rendered_body=rendered_body,
        concealed_sensitive_fields=conceal,
    )


@router.get(
    "/guardians/{guardian_id}/preferences",
    response_model=GuardianPreferenceSummary,
    operation_id="getGuardianPreferences",
)
async def get_guardian_preferences(
    guardian_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> GuardianPreferenceSummary:
    session, tenant = tenant_db
    guardian = await _require_guardian_pref_access(session, tenant, guardian_id)

    prefs = await session.scalar(
        select(GuardianPreference).where(
            GuardianPreference.school_id == tenant.school_id,
            GuardianPreference.guardian_id == guardian.id,
        )
    )
    if prefs is None:
        prefs = GuardianPreference(
            school_id=tenant.school_id,
            guardian_id=guardian.id,
            preferred_language=guardian.preferred_language if guardian.preferred_language in ("en", "ur") else "en",
            preferred_channel="portal",
            fallback_channel=None,
            consent_portal=True,
            consent_email=False,
            consent_whatsapp=False,
            consent_sms=False,
            updated_by_user_id=tenant.user_id,
        )
        session.add(prefs)
        await session.flush()

    return GuardianPreferenceSummary.model_validate(prefs)


@router.put(
    "/guardians/{guardian_id}/preferences",
    response_model=GuardianPreferenceSummary,
    operation_id="updateGuardianPreferences",
)
async def update_guardian_preferences(
    guardian_id: uuid.UUID,
    body: GuardianPreferenceUpdateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> GuardianPreferenceSummary:
    session, tenant = tenant_db
    guardian = await _require_guardian_pref_access(session, tenant, guardian_id)
    source = "family_portal" if guardian.user_id == tenant.user_id else "school_office"

    prefs = await session.scalar(
        select(GuardianPreference).where(
            GuardianPreference.school_id == tenant.school_id,
            GuardianPreference.guardian_id == guardian.id,
        )
    )
    if prefs is None:
        prefs = GuardianPreference(
            school_id=tenant.school_id,
            guardian_id=guardian.id,
            preferred_language="en",
            preferred_channel="portal",
            fallback_channel=None,
            consent_portal=True,
            consent_email=False,
            consent_whatsapp=False,
            consent_sms=False,
        )
        session.add(prefs)
        await session.flush()

    if body.preferred_language is not None:
        prefs.preferred_language = body.preferred_language
    if body.preferred_channel is not None:
        prefs.preferred_channel = body.preferred_channel
    if "fallback_channel" in body.model_fields_set:
        prefs.fallback_channel = body.fallback_channel

    for ch, attr in (
        ("portal", "consent_portal"),
        ("email", "consent_email"),
        ("whatsapp", "consent_whatsapp"),
        ("sms", "consent_sms"),
    ):
        new_val = getattr(body, attr)
        if new_val is not None and new_val != getattr(prefs, attr):
            setattr(prefs, attr, new_val)
            session.add(
                ConsentHistory(
                    school_id=tenant.school_id,
                    guardian_id=guardian.id,
                    channel=ch,
                    consented=new_val,
                    source=source,
                    actor_user_id=tenant.user_id,
                    reason=body.reason.strip() if body.reason else None,
                )
            )

    prefs.updated_by_user_id = tenant.user_id
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="guardian_preferences.updated",
        target_type="guardian",
        target_id=str(guardian.id),
        reason=body.reason.strip() if body.reason else None,
    )
    return GuardianPreferenceSummary.model_validate(prefs)


@router.get(
    "/guardians/{guardian_id}/consent-history",
    response_model=list[ConsentHistoryItem],
    operation_id="listGuardianConsentHistory",
)
async def list_guardian_consent_history(
    guardian_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[ConsentHistoryItem]:
    session, tenant = tenant_db
    await _require_guardian_pref_access(session, tenant, guardian_id)

    rows = (
        await session.scalars(
            select(ConsentHistory)
            .where(
                ConsentHistory.school_id == tenant.school_id,
                ConsentHistory.guardian_id == guardian_id,
            )
            .order_by(ConsentHistory.created_at.desc())
        )
    ).all()
    return [ConsentHistoryItem.model_validate(r) for r in rows]


@router.post(
    "/notifications/dispatch",
    response_model=DispatchBatchResponse,
    operation_id="dispatchNotificationOutbox",
)
async def dispatch_notification_outbox(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> DispatchBatchResponse:
    session, tenant = tenant_db
    await _require_template_manage(session, tenant)
    school = await session.scalar(select(School).where(School.id == tenant.school_id))
    assert school is not None
    policy = await _load_notification_policy(session, tenant.school_id)
    counts = await dispatch_pending_attendance_events(
        session, tenant.school_id, policy, timezone_name=school.timezone
    )
    return DispatchBatchResponse(**counts)


@router.get(
    "/notifications/deliveries",
    response_model=list[NotificationDeliverySummary],
    operation_id="listNotificationDeliveries",
)
async def list_notification_deliveries(
    status_filter: str | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[NotificationDeliverySummary]:
    session, tenant = tenant_db
    await _require_template_manage(session, tenant)
    stmt = select(NotificationDelivery).where(NotificationDelivery.school_id == tenant.school_id)
    if status_filter:
        stmt = stmt.where(NotificationDelivery.status == status_filter)
    rows = (await session.scalars(stmt.order_by(NotificationDelivery.created_at.desc()).limit(100))).all()
    return [NotificationDeliverySummary.model_validate(r) for r in rows]


@router.post(
    "/notifications/deliveries/{delivery_id}/reconcile",
    response_model=NotificationDeliverySummary,
    operation_id="reconcileNotificationDelivery",
)
async def reconcile_notification_delivery(
    delivery_id: uuid.UUID,
    body: DeliveryReconcileRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> NotificationDeliverySummary:
    session, tenant = tenant_db
    await _require_template_manage(session, tenant)
    delivery = await session.scalar(
        select(NotificationDelivery).where(
            NotificationDelivery.school_id == tenant.school_id,
            NotificationDelivery.id == delivery_id,
        )
    )
    if delivery is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found")

    delivery.status = body.resolved_status
    if body.resolved_status == "delivered":
        delivery.delivered_at = datetime.now(timezone.utc)
        delivery.last_error = None
    elif body.note:
        delivery.last_error = body.note.strip()
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="notification_delivery.reconciled",
        target_type="notification_delivery",
        target_id=str(delivery.id),
        reason=body.note,
        metadata={"resolved_status": body.resolved_status},
    )
    return NotificationDeliverySummary.model_validate(delivery)


@router.post(
    "/notifications/deliveries/{delivery_id}/retry",
    response_model=NotificationDeliverySummary,
    operation_id="retryNotificationDelivery",
)
async def retry_notification_delivery(
    delivery_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> NotificationDeliverySummary:
    session, tenant = tenant_db
    await _require_template_manage(session, tenant)
    delivery = await session.scalar(
        select(NotificationDelivery).where(
            NotificationDelivery.school_id == tenant.school_id,
            NotificationDelivery.id == delivery_id,
        )
    )
    if delivery is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found")
    if delivery.status == "unknown":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Uncertain delivery must be reconciled before retrying",
        )
    if delivery.attempts >= delivery.max_attempts:
        delivery.status = "operator_review"
        await session.flush()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Max retry attempts reached; moved to operator review",
        )

    delivery.attempts += 1
    delivery.status = "accepted"
    delivery.last_error = None
    await session.flush()
    return NotificationDeliverySummary.model_validate(delivery)


@router.post(
    "/notifications/callbacks/sandbox",
    response_model=SandboxCallbackResponse,
    operation_id="handleSandboxProviderCallback",
)
async def handle_sandbox_provider_callback(
    body: SandboxCallbackRequest,
    request: Request,
    x_provider_signature: str | None = Header(default=None, alias="X-Provider-Signature"),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> SandboxCallbackResponse:
    session, tenant = tenant_db
    secret = request.app.state.settings.secret_key
    if not verify_callback_signature(
        secret,
        x_provider_signature,
        body.provider_event_id,
        body.provider_ref,
        body.status,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid provider callback signature",
        )

    existing_cb = await session.scalar(
        select(ProviderCallbackEvent).where(
            ProviderCallbackEvent.school_id == tenant.school_id,
            ProviderCallbackEvent.provider_event_id == body.provider_event_id,
        )
    )
    if existing_cb is not None:
        return SandboxCallbackResponse(
            duplicate=True,
            delivery_id=existing_cb.delivery_id,
            delivery_status=existing_cb.event_status,
        )

    delivery = await session.scalar(
        select(NotificationDelivery).where(
            NotificationDelivery.school_id == tenant.school_id,
            NotificationDelivery.provider_ref == body.provider_ref,
        )
    )
    if delivery is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found")

    if body.status == "delivered":
        delivery.status = "delivered"
        delivery.delivered_at = datetime.now(timezone.utc)
        delivery.last_error = None
    elif body.status == "unknown":
        delivery.status = "unknown"
        delivery.last_error = body.error or "Unknown provider status; reconcile before retry"
    else:
        delivery.last_error = body.error or "Provider reported delivery failure"
        if delivery.attempts >= delivery.max_attempts:
            delivery.status = "operator_review"
        else:
            prefs = await session.scalar(
                select(GuardianPreference).where(
                    GuardianPreference.school_id == tenant.school_id,
                    GuardianPreference.guardian_id == delivery.guardian_id,
                )
            )
            policy = await _load_notification_policy(session, tenant.school_id)
            if (
                prefs is not None
                and prefs.fallback_channel
                and prefs.fallback_channel != delivery.channel
                and prefs.fallback_channel in policy.approved_channels
            ):
                delivery.channel = prefs.fallback_channel
            delivery.status = "failed"

    cb = ProviderCallbackEvent(
        school_id=tenant.school_id,
        delivery_id=delivery.id,
        provider_event_id=body.provider_event_id,
        provider_ref=body.provider_ref,
        event_status=body.status,
    )
    session.add(cb)
    await session.flush()

    return SandboxCallbackResponse(
        duplicate=False,
        delivery_id=delivery.id,
        delivery_status=delivery.status,
    )
