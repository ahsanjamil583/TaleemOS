from __future__ import annotations

import uuid
from datetime import date

from fastapi import HTTPException
from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import campuses_in_scope, has_permission, writable
from app.core.tenancy import TenantContext
from app.modules.finance import accounts_and_sequences as acct_svc
from app.modules.finance import schemas as s
from app.modules.finance.models import (
    CashbookEntry,
    FinancePeriod,
    FinancialAccount,
    FinancialAccountTransfer,
    FinancialContribution,
    SchoolPaymentAccount,
)

INFLOW_ENTRY_TYPES = (
    "receipt",
    "other_income",
    "opening_balance",
    "owner_contribution",
    "owner_loan",
    "transfer_in",
    "salary_reversal",
)


async def _assert_period_open(db: AsyncSession, school_id: uuid.UUID, period_key: str) -> None:
    period = await db.scalar(
        select(FinancePeriod).where(
            FinancePeriod.school_id == school_id, FinancePeriod.period_key == period_key
        )
    )
    if period is not None and period.status == "closed":
        raise HTTPException(
            status_code=409,
            detail=f"Finance period {period_key} is closed; reopen it with an audited reason first",
        )


async def lock_school_balance(db: AsyncSession, school_id: uuid.UUID) -> None:
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"fin_school_bal:{school_id}", 0)))
    )


async def _lock_account(db: AsyncSession, school_id: uuid.UUID, account_id: uuid.UUID) -> FinancialAccount:
    await lock_school_balance(db, school_id)
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"fin_acc:{school_id}:{account_id}", 0)))
    )
    acc = await db.scalar(
        select(FinancialAccount)
        .where(FinancialAccount.school_id == school_id, FinancialAccount.id == account_id)
        .with_for_update()
    )
    if acc is None:
        raise HTTPException(status_code=404, detail="Funding account not found")
    return acc


async def assert_account_in_scope(
    db: AsyncSession,
    actor: TenantContext,
    perm: str,
    account: FinancialAccount,
) -> None:
    allowed = await campuses_in_scope(db, actor, perm)
    if allowed is not None:
        if account.campus_id is None or account.campus_id not in allowed:
            raise HTTPException(
                status_code=403,
                detail="This funding account is outside your authorized campus scope",
            )


async def assert_sufficient_funds(
    db: AsyncSession,
    actor: TenantContext,
    amount_paisa: int,
    *,
    financial_account_id: uuid.UUID | None = None,
    entry_date: date | None = None,
    allow_overdraft: bool = False,
    campus_perm: str | None = None,
) -> FinancialAccount | None:
    """Verify sufficient funds under transaction/advisory lock before any outgoing payment."""
    if financial_account_id is None:
        raise HTTPException(409, "Select a funding account before recording an outgoing payment")
    acc = await _lock_account(db, actor.school_id, financial_account_id)
    if campus_perm:
        await assert_account_in_scope(db, actor, campus_perm, acc)
    if not acc.is_active:
        raise HTTPException(status_code=409, detail=f"Funding account '{acc.name}' is inactive")
    if allow_overdraft:
        if not await has_permission(db, actor, "finance.overdraft.manage"):
            raise HTTPException(status_code=403, detail="Overdraft authorization permission required")
        return acc
    available = await get_account_balance(db, actor.school_id, acc.id)
    if entry_date is not None:
        signed = case(
            (CashbookEntry.entry_type.in_(INFLOW_ENTRY_TYPES), CashbookEntry.amount_paisa),
            else_=-CashbookEntry.amount_paisa,
        )
        # Combine all earlier entries into the opening day, then check every later close.
        day = func.greatest(CashbookEntry.entry_date, entry_date)
        movements = await db.execute(
            select(day, func.sum(signed)).where(
                CashbookEntry.school_id == actor.school_id,
                CashbookEntry.status == "posted",
                CashbookEntry.financial_account_id == acc.id,
            ).group_by(day).order_by(day)
        )
        running = 0
        for close_date, change in movements:
            if close_date > entry_date and running == 0:
                available = min(available, 0)
            running += int(change)
            available = min(available, running)
    if available < amount_paisa:
        shortfall = amount_paisa - available
        raise HTTPException(
            status_code=409,
            detail={
                "code": "insufficient_funds",
                "message": (
                    f"Insufficient funds in {acc.name}: "
                    f"available PKR {available / 100:,.2f}, "
                    f"required PKR {amount_paisa / 100:,.2f}, "
                    f"shortfall PKR {shortfall / 100:,.2f}"
                ),
                "account_id": str(acc.id),
                "account_name": acc.name,
                "available_paisa": available,
                "required_paisa": amount_paisa,
                "shortfall_paisa": shortfall,
            },
        )
    return acc


async def compute_account_balances(
    db: AsyncSession,
    school_id: uuid.UUID,
    *,
    account_ids: list[uuid.UUID] | None = None,
) -> dict[uuid.UUID, int]:
    """Compute available balance in integer paisa per financial account from posted cashbook entries."""
    signed = case(
        (CashbookEntry.entry_type.in_(INFLOW_ENTRY_TYPES), CashbookEntry.amount_paisa),
        else_=-CashbookEntry.amount_paisa,
    )
    stmt = (
        select(CashbookEntry.financial_account_id, func.coalesce(func.sum(signed), 0))
        .where(
            CashbookEntry.school_id == school_id,
            CashbookEntry.status == "posted",
            CashbookEntry.financial_account_id.is_not(None),
        )
        .group_by(CashbookEntry.financial_account_id)
    )
    if account_ids is not None:
        if not account_ids:
            return {}
        stmt = stmt.where(CashbookEntry.financial_account_id.in_(account_ids))
    rows = (await db.execute(stmt)).all()
    return {acc_id: int(total) for acc_id, total in rows if acc_id is not None}


async def compute_unassigned_cashbook_balance(
    db: AsyncSession, school_id: uuid.UUID, *, allowed: set[uuid.UUID] | None = None
) -> int:
    """Balance of historical or unassigned cashbook entries without a financial_account_id."""
    signed = case(
        (CashbookEntry.entry_type.in_(INFLOW_ENTRY_TYPES), CashbookEntry.amount_paisa),
        else_=-CashbookEntry.amount_paisa,
    )
    stmt = select(func.coalesce(func.sum(signed), 0)).where(
        CashbookEntry.school_id == school_id,
        CashbookEntry.status == "posted",
        CashbookEntry.financial_account_id.is_(None),
    )
    if allowed is not None:
        stmt = stmt.where(CashbookEntry.campus_id.in_(allowed))
    return int(await db.scalar(stmt) or 0)


async def get_account_balance(
    db: AsyncSession, school_id: uuid.UUID, account_id: uuid.UUID
) -> int:
    balances = await compute_account_balances(db, school_id, account_ids=[account_id])
    return balances.get(account_id, 0)


async def resolve_financial_account_for_receiving(
    db: AsyncSession,
    school_id: uuid.UUID,
    receiving_account_id: uuid.UUID | None,
    payment_method: str,
) -> uuid.UUID | None:
    """Match a fee collection to a funding account via receiving_account_id or default cash account."""
    if receiving_account_id is not None:
        acc_id = await db.scalar(
            select(FinancialAccount.id).where(
                FinancialAccount.school_id == school_id,
                FinancialAccount.receiving_account_id == receiving_account_id,
                FinancialAccount.is_active.is_(True),
            )
        )
        if acc_id is not None:
            return acc_id
    if payment_method == "cash":
        acc_id = await db.scalar(
            select(FinancialAccount.id)
            .where(
                FinancialAccount.school_id == school_id,
                FinancialAccount.account_type == "cash",
                FinancialAccount.is_active.is_(True),
            )
            .order_by(FinancialAccount.is_default.desc(), FinancialAccount.created_at.asc())
        )
        return acc_id
    return None


def _account_out(acc: FinancialAccount, balance_paisa: int) -> s.FinancialAccountOut:
    return s.FinancialAccountOut(
        id=acc.id,
        school_id=acc.school_id,
        campus_id=acc.campus_id,
        account_type=acc.account_type,
        name=acc.name,
        receiving_account_id=acc.receiving_account_id,
        account_number=acc.account_number,
        bank_name=acc.bank_name,
        is_default=acc.is_default,
        is_active=acc.is_active,
        available_balance_paisa=balance_paisa,
        created_at=acc.created_at,
        updated_at=acc.updated_at,
    )


async def list_financial_accounts(
    db: AsyncSession,
    school_id: uuid.UUID,
    *,
    allowed: set[uuid.UUID] | None = None,
    active_only: bool = False,
) -> s.FinancialAccountsSummaryOut:
    stmt = select(FinancialAccount).where(FinancialAccount.school_id == school_id)
    if active_only:
        stmt = stmt.where(FinancialAccount.is_active.is_(True))
    if allowed is not None:
        stmt = stmt.where(
            FinancialAccount.campus_id.in_(allowed)
        )
    accounts = list(
        await db.scalars(stmt.order_by(FinancialAccount.is_default.desc(), FinancialAccount.name.asc()))
    )
    balances = await compute_account_balances(
        db, school_id, account_ids=[a.id for a in accounts]
    )
    out = [_account_out(a, balances.get(a.id, 0)) for a in accounts]
    unassigned = await compute_unassigned_cashbook_balance(db, school_id, allowed=allowed)
    return s.FinancialAccountsSummaryOut(
        total_available_paisa=sum(a.available_balance_paisa for a in out if a.is_active) + unassigned,
        unassigned_cashbook_balance_paisa=unassigned,
        accounts=out,
    )


async def _validate_receiving_account_link(
    db: AsyncSession, school_id: uuid.UUID, receiving_account_id: uuid.UUID | None
) -> None:
    if receiving_account_id is None:
        return
    exists = await db.scalar(
        select(SchoolPaymentAccount.id).where(
            SchoolPaymentAccount.school_id == school_id,
            SchoolPaymentAccount.id == receiving_account_id,
        )
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Linked receiving payment account not found")


async def create_financial_account(
    db: AsyncSession, actor: TenantContext, body: s.FinancialAccountCreate
) -> s.FinancialAccountOut:
    await writable(db, actor.school_id)
    name = body.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="Account name must be at least 2 characters")
    existing = await db.scalar(
        select(FinancialAccount.id).where(
            FinancialAccount.school_id == actor.school_id,
            func.lower(FinancialAccount.name) == name.lower(),
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Funding account '{name}' already exists")
    await _validate_receiving_account_link(db, actor.school_id, body.receiving_account_id)
    if body.is_default:
        if not await has_permission(db, actor, "finance.accounts.manage", require_school_wide=True):
            raise HTTPException(403, "Only school-wide account managers can change the school default")
        await db.execute(
            update(FinancialAccount)
            .where(
                FinancialAccount.school_id == actor.school_id,
                FinancialAccount.account_type == body.account_type,
            )
            .values(is_default=False)
        )
    acc = FinancialAccount(
        school_id=actor.school_id,
        campus_id=body.campus_id,
        account_type=body.account_type,
        name=name,
        receiving_account_id=body.receiving_account_id,
        account_number=body.account_number.strip() if body.account_number else None,
        bank_name=body.bank_name.strip() if body.bank_name else None,
        is_default=body.is_default,
        is_active=body.is_active,
        created_by_user_id=actor.user_id,
    )
    db.add(acc)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.funding_account.created",
        target_type="financial_account",
        target_id=str(acc.id),
        metadata={"name": acc.name, "account_type": acc.account_type},
    )
    return _account_out(acc, 0)


async def update_financial_account(
    db: AsyncSession, actor: TenantContext, account_id: uuid.UUID, body: s.FinancialAccountUpdate
) -> s.FinancialAccountOut:
    await writable(db, actor.school_id)
    acc = await _lock_account(db, actor.school_id, account_id)
    await assert_account_in_scope(db, actor, "finance.accounts.manage", acc)
    if "campus_id" in body.model_fields_set:
        allowed = await campuses_in_scope(db, actor, "finance.accounts.manage")
        if allowed is not None and body.campus_id not in allowed:
            raise HTTPException(403, "Select an authorized campus")
    if body.name is not None:
        name = body.name.strip()
        if len(name) < 2:
            raise HTTPException(status_code=422, detail="Account name must be at least 2 characters")
        dup = await db.scalar(
            select(FinancialAccount.id).where(
                FinancialAccount.school_id == actor.school_id,
                FinancialAccount.id != acc.id,
                func.lower(FinancialAccount.name) == name.lower(),
            )
        )
        if dup is not None:
            raise HTTPException(status_code=409, detail=f"Funding account '{name}' already exists")
        acc.name = name
    if "campus_id" in body.model_fields_set:
        acc.campus_id = body.campus_id
    if "receiving_account_id" in body.model_fields_set:
        await _validate_receiving_account_link(db, actor.school_id, body.receiving_account_id)
        acc.receiving_account_id = body.receiving_account_id
    if "account_number" in body.model_fields_set:
        acc.account_number = body.account_number.strip() if body.account_number else None
    if "bank_name" in body.model_fields_set:
        acc.bank_name = body.bank_name.strip() if body.bank_name else None
    if body.is_default is True:
        if not await has_permission(db, actor, "finance.accounts.manage", require_school_wide=True):
            raise HTTPException(403, "Only school-wide account managers can change the school default")
        await db.execute(
            update(FinancialAccount)
            .where(
                FinancialAccount.school_id == actor.school_id,
                FinancialAccount.account_type == acc.account_type,
                FinancialAccount.id != acc.id,
            )
            .values(is_default=False)
        )
        acc.is_default = True
    elif body.is_default is False:
        acc.is_default = False
    if body.is_active is not None:
        acc.is_active = body.is_active
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.funding_account.updated",
        target_type="financial_account",
        target_id=str(acc.id),
        metadata={"name": acc.name, "is_active": acc.is_active},
    )
    balance = await get_account_balance(db, actor.school_id, acc.id)
    return _account_out(acc, balance)


async def add_funds(
    db: AsyncSession, actor: TenantContext, body: s.FinancialContributionCreate
) -> s.FinancialContributionOut:
    await writable(db, actor.school_id)
    await _assert_period_open(db, actor.school_id, body.entry_date.strftime("%Y-%m"))
    acc = await _lock_account(db, actor.school_id, body.financial_account_id)
    await assert_account_in_scope(db, actor, "finance.funds.add", acc)
    if acc.campus_id and body.campus_id and acc.campus_id != body.campus_id:
        raise HTTPException(422, "The campus must match the funding account")
    if not acc.is_active:
        raise HTTPException(status_code=409, detail=f"Funding account '{acc.name}' is inactive")

    ref = (
        body.reference.strip()
        if body.reference and body.reference.strip()
        else await acct_svc.next_sequence_number(
            db, actor.school_id, "funding_ref", body.entry_date.year
        )
    )
    dup_ref = await db.scalar(
        select(FinancialContribution.id).where(
            FinancialContribution.school_id == actor.school_id,
            FinancialContribution.reference == ref,
        )
    )
    if dup_ref is not None:
        raise HTTPException(status_code=409, detail=f"Funding reference '{ref}' already exists")

    campus_id = body.campus_id if body.campus_id is not None else acc.campus_id
    cb = CashbookEntry(
        school_id=actor.school_id,
        campus_id=campus_id,
        financial_account_id=acc.id,
        entry_date=body.entry_date,
        entry_type=body.entry_type,
        category=body.entry_type,
        amount_paisa=body.amount_paisa,
        description=f"[{ref}] {body.description.strip()}",
        status="posted",
        created_by_user_id=actor.user_id,
    )
    db.add(cb)
    await db.flush()

    contrib = FinancialContribution(
        school_id=actor.school_id,
        campus_id=campus_id,
        financial_account_id=acc.id,
        entry_type=body.entry_type,
        amount_paisa=body.amount_paisa,
        entry_date=body.entry_date,
        reference=ref,
        description=body.description.strip(),
        cashbook_entry_id=cb.id,
        created_by_user_id=actor.user_id,
    )
    db.add(contrib)
    await db.flush()
    cb.source_payment_id = contrib.id
    await db.flush()

    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.funds.added",
        target_type="financial_contribution",
        target_id=str(contrib.id),
        metadata={
            "entry_type": body.entry_type,
            "financial_account_id": str(acc.id),
            "amount_paisa": body.amount_paisa,
            "reference": ref,
        },
    )
    return s.FinancialContributionOut(
        id=contrib.id,
        school_id=contrib.school_id,
        campus_id=contrib.campus_id,
        financial_account_id=contrib.financial_account_id,
        account_name=acc.name,
        entry_type=contrib.entry_type,
        amount_paisa=contrib.amount_paisa,
        entry_date=contrib.entry_date,
        reference=contrib.reference,
        description=contrib.description,
        cashbook_entry_id=contrib.cashbook_entry_id,
        created_at=contrib.created_at,
    )


async def list_contributions(
    db: AsyncSession, school_id: uuid.UUID, *, allowed: set[uuid.UUID] | None = None
) -> list[s.FinancialContributionOut]:
    stmt = (
        select(FinancialContribution, FinancialAccount.name)
        .join(
            FinancialAccount,
            (FinancialAccount.school_id == FinancialContribution.school_id)
            & (FinancialAccount.id == FinancialContribution.financial_account_id),
        )
        .where(FinancialContribution.school_id == school_id)
        .order_by(FinancialContribution.entry_date.desc(), FinancialContribution.created_at.desc())
    )
    if allowed is not None:
        stmt = stmt.where(
            FinancialContribution.campus_id.in_(allowed)
        )
    rows = (await db.execute(stmt)).all()
    return [
        s.FinancialContributionOut(
            id=c.id,
            school_id=c.school_id,
            campus_id=c.campus_id,
            financial_account_id=c.financial_account_id,
            account_name=acc_name,
            entry_type=c.entry_type,
            amount_paisa=c.amount_paisa,
            entry_date=c.entry_date,
            reference=c.reference,
            description=c.description,
            cashbook_entry_id=c.cashbook_entry_id,
            created_at=c.created_at,
        )
        for c, acc_name in rows
    ]


async def transfer_between_accounts(
    db: AsyncSession, actor: TenantContext, body: s.FinancialAccountTransferCreate
) -> s.FinancialAccountTransferOut:
    await writable(db, actor.school_id)
    if body.from_account_id == body.to_account_id:
        raise HTTPException(status_code=422, detail="Source and destination accounts must be different")
    await _assert_period_open(db, actor.school_id, body.transfer_date.strftime("%Y-%m"))

    first_id, second_id = sorted((body.from_account_id, body.to_account_id))
    locked_first = await _lock_account(db, actor.school_id, first_id)
    locked_second = await _lock_account(db, actor.school_id, second_id)
    from_acc = locked_first if locked_first.id == body.from_account_id else locked_second
    to_acc = locked_second if locked_second.id == body.to_account_id else locked_first

    await assert_account_in_scope(db, actor, "finance.transfer", to_acc)
    if not from_acc.is_active:
        raise HTTPException(status_code=409, detail=f"Source account '{from_acc.name}' is inactive")
    if not to_acc.is_active:
        raise HTTPException(status_code=409, detail=f"Destination account '{to_acc.name}' is inactive")

    await assert_sufficient_funds(
        db,
        actor,
        body.amount_paisa,
        financial_account_id=from_acc.id,
        entry_date=body.transfer_date,
        campus_perm="finance.transfer",
    )

    ref = (
        body.reference.strip()
        if body.reference and body.reference.strip()
        else await acct_svc.next_sequence_number(
            db, actor.school_id, "transfer_ref", body.transfer_date.year
        )
    )
    dup_ref = await db.scalar(
        select(FinancialAccountTransfer.id).where(
            FinancialAccountTransfer.school_id == actor.school_id,
            FinancialAccountTransfer.reference == ref,
        )
    )
    if dup_ref is not None:
        raise HTTPException(status_code=409, detail=f"Transfer reference '{ref}' already exists")

    transfer = FinancialAccountTransfer(
        school_id=actor.school_id,
        from_account_id=from_acc.id,
        to_account_id=to_acc.id,
        amount_paisa=body.amount_paisa,
        transfer_date=body.transfer_date,
        reference=ref,
        description=body.description.strip(),
        created_by_user_id=actor.user_id,
    )
    db.add(transfer)
    await db.flush()

    desc = body.description.strip()
    db.add(
        CashbookEntry(
            school_id=actor.school_id,
            campus_id=from_acc.campus_id,
            financial_account_id=from_acc.id,
            entry_date=body.transfer_date,
            entry_type="transfer_out",
            category="account_transfer",
            amount_paisa=body.amount_paisa,
            description=f"[{ref}] Transfer to {to_acc.name}: {desc}"[:300],
            source_payment_id=transfer.id,
            status="posted",
            created_by_user_id=actor.user_id,
        )
    )
    db.add(
        CashbookEntry(
            school_id=actor.school_id,
            campus_id=to_acc.campus_id,
            financial_account_id=to_acc.id,
            entry_date=body.transfer_date,
            entry_type="transfer_in",
            category="account_transfer",
            amount_paisa=body.amount_paisa,
            description=f"[{ref}] Transfer from {from_acc.name}: {desc}"[:300],
            source_payment_id=transfer.id,
            status="posted",
            created_by_user_id=actor.user_id,
        )
    )
    await db.flush()

    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.account.transferred",
        target_type="financial_account_transfer",
        target_id=str(transfer.id),
        metadata={
            "from_account_id": str(from_acc.id),
            "to_account_id": str(to_acc.id),
            "amount_paisa": body.amount_paisa,
            "reference": ref,
        },
    )
    return s.FinancialAccountTransferOut(
        id=transfer.id,
        school_id=transfer.school_id,
        from_account_id=transfer.from_account_id,
        from_account_name=from_acc.name,
        to_account_id=transfer.to_account_id,
        to_account_name=to_acc.name,
        amount_paisa=transfer.amount_paisa,
        transfer_date=transfer.transfer_date,
        reference=transfer.reference,
        description=transfer.description,
        created_at=transfer.created_at,
    )


async def list_transfers(
    db: AsyncSession, school_id: uuid.UUID, *, allowed: set[uuid.UUID] | None = None
) -> list[s.FinancialAccountTransferOut]:
    rows = list(
        await db.scalars(
            select(FinancialAccountTransfer)
            .where(FinancialAccountTransfer.school_id == school_id)
            .order_by(
                FinancialAccountTransfer.transfer_date.desc(),
                FinancialAccountTransfer.created_at.desc(),
            )
        )
    )
    if not rows:
        return []
    acc_ids = {r.from_account_id for r in rows} | {r.to_account_id for r in rows}
    accs = {
        a.id: a
        for a in await db.scalars(
            select(FinancialAccount).where(
                FinancialAccount.school_id == school_id, FinancialAccount.id.in_(acc_ids)
            )
        )
    }
    out: list[s.FinancialAccountTransferOut] = []
    for r in rows:
        from_acc = accs.get(r.from_account_id)
        to_acc = accs.get(r.to_account_id)
        if allowed is not None:
            from_ok = from_acc is not None and from_acc.campus_id in allowed
            to_ok = to_acc is not None and to_acc.campus_id in allowed
            if not (from_ok and to_ok):
                continue
        out.append(
            s.FinancialAccountTransferOut(
                id=r.id,
                school_id=r.school_id,
                from_account_id=r.from_account_id,
                from_account_name=from_acc.name if from_acc else "Unknown",
                to_account_id=r.to_account_id,
                to_account_name=to_acc.name if to_acc else "Unknown",
                amount_paisa=r.amount_paisa,
                transfer_date=r.transfer_date,
                reference=r.reference,
                description=r.description,
                created_at=r.created_at,
            )
        )
    return out
