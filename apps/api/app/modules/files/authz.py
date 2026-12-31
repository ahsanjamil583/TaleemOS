"""Centralized file authorization and linked-record dependency checker.

Security invariants:
- Default-deny for restricted, confidential, or ambiguous ownership.
- Financial evidence (payment proofs, QR images, bank/wallet receipts) ALWAYS
  requires ``fees.collect`` or ``fees.refund``. Neither ``files.read`` alone nor
  ``setup.manage`` bypasses financial document privacy.
- Campus-scoped actors only see/download files inside their authorized campuses.
- Dependency checks inspect every known module referencing ``stored_files`` so
  referenced records are never deleted prematurely.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import any_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import campuses_in_scope, has_permission
from app.core.tenancy import TenantContext
from app.modules.communications.models import Circular
from app.modules.documents.models import PrintTemplate
from app.modules.files.models import StoredFile
from app.modules.finance.models import FeePaymentSubmission, SchoolPaymentAccount
from app.modules.finance.scope import submission_campuses

FINANCIAL_CLASSIFICATIONS = frozenset({"financial_evidence"})
FINANCIAL_MODULES = frozenset({"finance"})
FINANCIAL_CATEGORIES = frozenset({"payment_proofs", "payment_qr", "receipts", "invoices"})
PAYROLL_MODULES = frozenset({"payroll"})
PAYROLL_CATEGORIES = frozenset({"payroll", "payslips"})
FORM_ATTACHMENT_MODULES = frozenset({"forms"})
FORM_ATTACHMENT_CATEGORIES = frozenset({"form_attachments"})
LOGO_PREFIX = "stored-file:"


@dataclass(frozen=True)
class FileDependency:
    module: str
    record_type: str
    record_id: str
    label: str
    protected: bool = True


async def find_file_dependencies(
    db: AsyncSession,
    school_id: uuid.UUID,
    file_id: uuid.UUID,
) -> list[FileDependency]:
    """Return every known record referencing ``file_id`` inside ``school_id``."""
    deps: list[FileDependency] = []

    # 1. Fee payment proof submissions
    subs = list(
        await db.scalars(
            select(FeePaymentSubmission).where(
                FeePaymentSubmission.school_id == school_id,
                FeePaymentSubmission.proof_file_id == file_id,
            )
        )
    )
    for sub in subs:
        deps.append(
            FileDependency(
                module="finance",
                record_type="fee_payment_submission",
                record_id=str(sub.id),
                label=f"Payment proof ({sub.status}, ref: {sub.transaction_reference or '—'})",
                protected=True,
            )
        )

    # 2. School payment account QR codes
    accts = list(
        await db.scalars(
            select(SchoolPaymentAccount).where(
                SchoolPaymentAccount.school_id == school_id,
                SchoolPaymentAccount.qr_file_id == file_id,
            )
        )
    )
    for acc in accts:
        deps.append(
            FileDependency(
                module="finance",
                record_type="school_payment_account",
                record_id=str(acc.id),
                label=f"Payment QR code for {acc.label}",
                protected=True,
            )
        )

    # 3. Circular attachments (UUID array column)
    circulars = list(
        await db.scalars(
            select(Circular).where(
                Circular.school_id == school_id,
                file_id == any_(Circular.attachment_ids),
            )
        )
    )
    for circ in circulars:
        deps.append(
            FileDependency(
                module="communications",
                record_type="circular",
                record_id=str(circ.id),
                label=f"Circular attachment: {circ.title}",
                protected=True,
            )
        )

    # 4. Document template logos
    logo_token = f"{LOGO_PREFIX}{file_id}"
    templates = list(
        await db.scalars(
            select(PrintTemplate).where(
                PrintTemplate.school_id == school_id,
                PrintTemplate.logo_url.contains(str(file_id)),
            )
        )
    )
    for tmpl in templates:
        if tmpl.logo_url and (logo_token in tmpl.logo_url or str(file_id) in tmpl.logo_url):
            deps.append(
                FileDependency(
                    module="documents",
                    record_type="document_template",
                    record_id=str(tmpl.id),
                    label=f"Document template logo ({tmpl.doc_type})",
                    protected=True,
                )
            )

    return deps


def is_payroll_file(record: StoredFile) -> bool:
    return (
        (record.source_module or "").lower() in PAYROLL_MODULES
        or (record.category or "").lower() in PAYROLL_CATEGORIES
    )


def is_form_attachment(record: StoredFile) -> bool:
    return (
        (record.source_module or "").lower() in FORM_ATTACHMENT_MODULES
        or (record.category or "").lower() in FORM_ATTACHMENT_CATEGORIES
    )


def is_financial_file(record: StoredFile, deps: list[FileDependency] | None = None) -> bool:
    # Payroll files are strictly governed by payroll.read, never general finance permissions.
    if is_payroll_file(record):
        return False
    if (record.classification or "").lower() in FINANCIAL_CLASSIFICATIONS:
        return True
    if (record.source_module or "").lower() in FINANCIAL_MODULES:
        return True
    if (record.category or "").lower() in FINANCIAL_CATEGORIES:
        return True
    if deps and any(d.module == "finance" for d in deps):
        return True
    return False


async def get_actor_file_scope(
    db: AsyncSession,
    actor: TenantContext,
) -> dict[str, object]:
    """Compute effective file permissions and campus scopes once per request."""
    can_read_general = (
        await has_permission(db, actor, "files.read")
        or await has_permission(db, actor, "files.upload")
        or await has_permission(db, actor, "setup.manage")
    )
    can_manage_files = await has_permission(db, actor, "setup.manage") or await has_permission(
        db, actor, "files.upload"
    )
    can_read_finance = (
        await has_permission(db, actor, "fees.collect")
        or await has_permission(db, actor, "fees.refund")
    )
    can_read_sensitive = await has_permission(db, actor, "students.read_sensitive")
    can_read_payroll = await has_permission(db, actor, "payroll.read")
    can_read_audit = (
        await has_permission(db, actor, "audit.read")
        or await has_permission(db, actor, "roles.read")
        or await has_permission(db, actor, "roles.manage")
    )
    can_export_school = await has_permission(db, actor, "records.export", require_school_wide=True)

    # Campus scope: None means school-wide access; a set means restricted to those campus IDs.
    file_campuses: set[uuid.UUID] | None = None
    if await has_permission(db, actor, "files.read"):
        file_campuses = await campuses_in_scope(db, actor, "files.read")
    elif await has_permission(db, actor, "setup.manage"):
        file_campuses = await campuses_in_scope(db, actor, "setup.manage")
    elif await has_permission(db, actor, "files.upload"):
        file_campuses = await campuses_in_scope(db, actor, "files.upload")

    finance_campuses: set[uuid.UUID] | None = None
    if await has_permission(db, actor, "fees.collect"):
        finance_campuses = await campuses_in_scope(db, actor, "fees.collect")
    elif await has_permission(db, actor, "fees.refund"):
        finance_campuses = await campuses_in_scope(db, actor, "fees.refund")

    payroll_campuses: set[uuid.UUID] | None = None
    if can_read_payroll:
        payroll_campuses = await campuses_in_scope(db, actor, "payroll.read")

    return {
        "can_read_general": can_read_general,
        "can_manage_files": can_manage_files,
        "can_read_finance": can_read_finance,
        "can_read_sensitive": can_read_sensitive,
        "can_read_payroll": can_read_payroll,
        "can_read_audit": can_read_audit,
        "can_export_school": can_export_school,
        "file_campuses": file_campuses,
        "finance_campuses": finance_campuses,
        "payroll_campuses": payroll_campuses,
    }


async def can_access_file(
    db: AsyncSession,
    actor: TenantContext,
    record: StoredFile,
    *,
    scope: dict[str, object] | None = None,
    deps: list[FileDependency] | None = None,
) -> bool:
    """Return True iff ``actor`` is authorized to view metadata/download ``record``."""
    if record.school_id != actor.school_id:
        return False
    if scope is None:
        scope = await get_actor_file_scope(db, actor)
    if deps is None:
        deps = await find_file_dependencies(db, actor.school_id, record.id)

    # Form attachments are confidential: general files.read alone must NOT expose them.
    # For guardians, access is revoked immediately if the linked child relationship is revoked.
    if is_form_attachment(record):
        if actor.context_type != "guardian":
            if await has_permission(db, actor, "forms.responses.read") or await has_permission(
                db, actor, "setup.manage"
            ):
                return True
            return record.uploaded_by_user_id == actor.user_id

        if record.uploaded_by_user_id != actor.user_id:
            return False

        from datetime import datetime, timezone

        from app.modules.files.models import AuditEvent
        from app.modules.guardians.models import Guardian, StudentGuardianLink
        from app.modules.students.models import Student

        upload_ev = await db.scalar(
            select(AuditEvent).where(
                AuditEvent.school_id == actor.school_id,
                AuditEvent.action == "form.attachment_uploaded",
                AuditEvent.target_type == "stored_file",
                AuditEvent.target_id == str(record.id),
            )
        )
        if upload_ev is None:
            return False
        bound_student = (upload_ev.metadata_json or {}).get("student_id")
        if bound_student:
            try:
                student_uuid = uuid.UUID(str(bound_student))
            except ValueError:
                return False
            now = datetime.now(timezone.utc)
            link_ok = await db.scalar(
                select(Student.id)
                .select_from(StudentGuardianLink)
                .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
                .join(Student, Student.id == StudentGuardianLink.student_id)
                .where(
                    StudentGuardianLink.school_id == actor.school_id,
                    Guardian.school_id == actor.school_id,
                    Guardian.user_id == actor.user_id,
                    Student.school_id == actor.school_id,
                    Student.id == student_uuid,
                    Student.current_status == "active",
                    StudentGuardianLink.revoked_at.is_(None),
                    StudentGuardianLink.verified_at.is_not(None),
                    (StudentGuardianLink.expires_at.is_(None))
                    | (StudentGuardianLink.expires_at > now),
                )
                .limit(1)
            )
            return link_ok is not None
        return True

    # Payroll files ALWAYS require payroll.read and its specific campus scope
    # (never bypassed by fees.collect, setup.manage, or general files.read campus grants).
    if is_payroll_file(record):
        if not scope["can_read_payroll"]:
            return False
        pay_campuses = scope["payroll_campuses"]
        if pay_campuses is not None:
            # Fail closed for unassigned/school-wide payroll files when actor is campus-scoped
            if record.campus_id is None:
                return False
            return record.campus_id in pay_campuses
        return True

    # Financial evidence guard: strictly requires finance permission regardless of files.read/setup.manage
    if is_financial_file(record, deps):
        if not scope["can_read_finance"]:
            return False
        fin_campuses = scope["finance_campuses"]
        if fin_campuses is not None:
            # Campus-scoped finance user: verify either file.campus_id or linked submission campuses
            if record.campus_id is not None:
                return record.campus_id in fin_campuses
            sub_ids = [uuid.UUID(d.record_id) for d in deps if d.record_type == "fee_payment_submission"]
            if not sub_ids:
                return False
            sub_cmap = await submission_campuses(db, actor.school_id, sub_ids)
            for sid in sub_ids:
                cs = sub_cmap.get(sid)
                if not cs or not cs <= fin_campuses:
                    return False
            return True
        return True

    # Restricted / confidential student files require students.read_sensitive
    if (record.classification or "").lower() == "restricted" and not scope["can_read_sensitive"]:
        return False

    # General file access check
    if not scope["can_read_general"]:
        return False

    file_campuses = scope["file_campuses"]
    if file_campuses is not None:
        # Campus-restricted actors cannot read unassigned (school-wide/ambiguous) files unless they uploaded them
        if record.campus_id is None:
            return record.uploaded_by_user_id == actor.user_id
        return record.campus_id in file_campuses

    return True
