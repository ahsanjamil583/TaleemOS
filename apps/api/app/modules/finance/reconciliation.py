from __future__ import annotations

import csv
import io
import uuid
from datetime import date
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from sqlalchemy import func, select
from app.core.policy import campuses_in_scope
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.finance import schemas as s
from app.modules.finance.models import BankSettlementLine, FeePayment, SchoolPaymentAccount


def _parse_amount_paisa(raw: str, *, in_rupees: bool) -> int:
    cleaned = raw.strip().replace(",", "").replace("PKR", "").strip()
    try:
        value = Decimal(cleaned)
        if not value.is_finite() or value <= 0 or value >= 2**63:
            raise ValueError("Invalid amount")
        paisa = value * 100 if in_rupees else value
        if paisa != paisa.to_integral_value() or paisa >= 2**63:
            raise ValueError("Amount must be in whole paisa")
        return int(paisa)
    except InvalidOperation as exc:
        raise ValueError("Invalid amount") from exc


async def _lock_ledger(db, actor, account_id=None):
    sid = actor.school_id
    if await campuses_in_scope(db, actor, "fees.collect") is not None:
        raise HTTPException(403, "School-wide reconciliation permission required")
    if account_id and not await db.scalar(select(SchoolPaymentAccount.id).where(
        SchoolPaymentAccount.school_id == sid, SchoolPaymentAccount.id == account_id
    )):
        raise HTTPException(404, "Receiving account not found")
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"settlement:{sid}", 0))))


async def _groups(db, sid):
    # Only payments from one approved submission can form a combined transaction.
    groups = defaultdict(list)
    linked = set(await db.scalars(select(BankSettlementLine.matched_payment_id).where(
        BankSettlementLine.school_id == sid, BankSettlementLine.matched_payment_id.is_not(None))))
    payments = await db.scalars(select(FeePayment).where(
        FeePayment.school_id == sid, FeePayment.status == "confirmed",
    ).order_by(FeePayment.id))
    for p in payments:
        groups[p.submission_id or p.id].append(p)
    return [group for group in groups.values()
            if not any(p.id in linked or p.settlement_id for p in group)]


async def _attach(db, sid, line, group):
    ids = [p.id for p in group]
    locked = list(await db.scalars(select(FeePayment).where(
        FeePayment.school_id == sid, FeePayment.id.in_(ids),
        FeePayment.status == "confirmed", FeePayment.settlement_id.is_(None)
    ).order_by(FeePayment.id).with_for_update()))
    if len(locked) != len(ids):
        raise HTTPException(409, "Payment changed. Refresh the statement.")
    line.matched_payment_id = group[0].id
    line.match_status = "matched"
    await db.flush()
    for p in locked:
        p.settlement_id = line.id


async def import_bank_statement_csv(
    db: AsyncSession,
    actor: TenantContext,
    body: s.BankStatementCsvImportRequest,
) -> s.BankStatementImportResultOut:
    sid = actor.school_id
    reader = csv.DictReader(io.StringIO(body.csv_text.strip()))
    if not reader.fieldnames:
        raise HTTPException(status_code=422, detail="CSV file is empty or missing headers")

    field_map = {f.strip().lower(): f for f in reader.fieldnames if f}
    date_key = field_map.get(body.date_col.strip().lower())
    ref_key = field_map.get(body.ref_col.strip().lower())
    amt_key = field_map.get(body.amount_col.strip().lower())
    if not date_key or not ref_key or not amt_key:
        raise HTTPException(
            status_code=422,
            detail=f"Missing required CSV columns ({body.date_col}, {body.ref_col}, {body.amount_col})",
        )

    await _lock_ledger(db, actor, body.receiving_account_id)
    existing_lines = {
        (ln.settlement_date, ln.reference.strip().upper(), ln.amount_paisa)
        for ln in await db.scalars(select(BankSettlementLine).where(
            BankSettlementLine.school_id == sid,
            BankSettlementLine.receiving_account_id.is_not_distinct_from(body.receiving_account_id)))
    }
    candidates_by_key = defaultdict(list)
    for group in await _groups(db, sid):
        payment = group[0]
        if body.receiving_account_id and body.receiving_account_id != payment.receiving_account_id:
            continue
        if payment.reference:
            key = (payment.reference.strip().upper(), payment.payment_date, sum(p.amount_paisa for p in group))
            candidates_by_key[key].append(group)

    previews: list[s.BankStatementRowPreviewOut] = []
    imported_count = matched_count = unmatched_count = dup_count = 0
    seen_in_batch: set[tuple[date, str, int]] = set()

    for idx, row in enumerate(reader, start=1):
        raw_date = (row.get(date_key) or "").strip()
        raw_ref = (row.get(ref_key) or "").strip().upper()
        raw_amt = (row.get(amt_key) or "").strip()
        if not raw_date or not raw_ref or not raw_amt or len(raw_ref) > 120:
            raise HTTPException(422, f"Invalid statement row {idx}")
        try:
            st_date = date.fromisoformat(raw_date[:10])
            amt_paisa = _parse_amount_paisa(raw_amt, in_rupees=body.amount_in_rupees)
        except ValueError as exc:
            raise HTTPException(
                status_code=422, detail=f"Row {idx}: invalid date or amount ({exc})"
            ) from exc

        key = (st_date, raw_ref, amt_paisa)
        if key in existing_lines or key in seen_in_batch:
            dup_count += 1
            previews.append(
                s.BankStatementRowPreviewOut(
                    row_number=idx,
                    settlement_date=st_date,
                    reference=raw_ref,
                    amount_paisa=amt_paisa,
                    status="duplicate",
                )
            )
            continue

        seen_in_batch.add(key)
        candidates = candidates_by_key[(raw_ref, st_date, amt_paisa)]
        if len(candidates) == 1:
            group = candidates[0]
            status_str = "matched"
            matched_pid = group[0].id
            matched_rcp = ", ".join(p.receipt_number for p in group)
            matched_count += 1
        elif len(candidates) > 1:
            status_str = "ambiguous"
            matched_pid = None
            matched_rcp = None
            unmatched_count += 1
        else:
            status_str = "unmatched"
            matched_pid = None
            matched_rcp = None
            unmatched_count += 1

        if not body.dry_run:
            line = BankSettlementLine(
                school_id=sid, settlement_date=st_date, reference=raw_ref,
                receiving_account_id=body.receiving_account_id, amount_paisa=amt_paisa,
                match_status="unmatched",
            )
            db.add(line)
            if matched_pid:
                await _attach(db, sid, line, candidates[0])
            imported_count += 1

        previews.append(
            s.BankStatementRowPreviewOut(
                row_number=idx,
                settlement_date=st_date,
                reference=raw_ref,
                amount_paisa=amt_paisa,
                status=status_str,  # type: ignore[arg-type]
                matched_payment_id=matched_pid,
                matched_receipt_number=matched_rcp,
            )
        )

    if not body.dry_run and imported_count > 0:
        await db.flush()
        await record_audit_event(
            db,
            school_id=sid,
            actor_user_id=actor.user_id,
            actor_context=actor.context_type,
            action="finance.bank_statement.imported",
            target_type="bank_settlement_batch",
            target_id=str(sid),
            metadata={"imported": imported_count, "matched": matched_count, "duplicates": dup_count},
        )

    return s.BankStatementImportResultOut(
        dry_run=body.dry_run,
        total_rows=len(previews),
        imported_count=imported_count,
        matched_count=matched_count,
        unmatched_count=unmatched_count,
        duplicate_count=dup_count,
        rows=previews,
    )


async def manually_match_settlement(
    db: AsyncSession,
    actor: TenantContext,
    line_id: uuid.UUID,
    body: s.BankSettlementManualMatchRequest,
) -> s.BankSettlementOut:
    sid = actor.school_id
    await _lock_ledger(db, actor)
    line = await db.scalar(
        select(BankSettlementLine)
        .where(BankSettlementLine.school_id == sid, BankSettlementLine.id == line_id)
        .with_for_update()
    )
    if line is None:
        raise HTTPException(status_code=404, detail="Bank settlement line not found")
    if line.match_status == "matched":
        raise HTTPException(status_code=409, detail="Bank settlement line is already matched")
    group = next((g for g in await _groups(db, sid) if any(p.id == body.payment_id for p in g)), None)
    if not group:
        raise HTTPException(409, "Payment unavailable or already matched")
    payment = group[0]
    if line.receiving_account_id and line.receiving_account_id != payment.receiving_account_id:
        raise HTTPException(422, "Receiving account mismatch")
    amount_matches = sum(p.amount_paisa for p in group) == line.amount_paisa
    ref_matches = (payment.reference or "").strip().upper() == line.reference.strip().upper()
    if not (amount_matches and ref_matches and line.settlement_date == payment.payment_date):
        if len((body.exception_reason or "").strip()) < 5:
            raise HTTPException(422, "Explain the difference in amount, reference or date")
    await _attach(db, sid, line, group)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.bank_settlement.matched",
        target_type="bank_settlement_line",
        target_id=str(line.id),
        reason=body.exception_reason,
        metadata={
            "payment_id": str(payment.id),
            "receipt_numbers": [p.receipt_number for p in group],
            "amount_matched": amount_matches,
        },
    )
    return s.BankSettlementOut(
        id=line.id,
        receiving_account_id=line.receiving_account_id,
        receipt_numbers=[p.receipt_number for p in group],
        school_id=line.school_id,
        settlement_date=line.settlement_date,
        reference=line.reference,
        amount_paisa=line.amount_paisa,
        matched_payment_id=line.matched_payment_id,
        match_status=line.match_status,
    )

async def record_line(db, actor, body):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["date", "reference", "amount"])
    writer.writerow([body.settlement_date, body.reference, body.amount_paisa])
    result = await import_bank_statement_csv(db, actor, s.BankStatementCsvImportRequest(
        csv_text=stream.getvalue(), amount_in_rupees=False, receiving_account_id=body.receiving_account_id))
    if not result.imported_count:
        raise HTTPException(409, "Statement line already recorded")
    return await db.scalar(select(BankSettlementLine).where(
        BankSettlementLine.school_id == actor.school_id,
        BankSettlementLine.settlement_date == body.settlement_date,
        BankSettlementLine.receiving_account_id.is_not_distinct_from(body.receiving_account_id),
        BankSettlementLine.reference == body.reference.strip().upper(),
        BankSettlementLine.amount_paisa == body.amount_paisa,
    ))
