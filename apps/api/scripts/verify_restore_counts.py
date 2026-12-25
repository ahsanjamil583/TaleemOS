"""Compare row counts, financial checksums, and approved storage files across all tables."""

import argparse
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine, text

FINANCIAL_CHECKSUM_QUERIES: tuple[tuple[str, str], ...] = (
    ("fee_invoices", "SELECT COUNT(*), COALESCE(SUM(net_amount_paisa), 0) FROM fee_invoices"),
    ("fee_payments", "SELECT COUNT(*), COALESCE(SUM(amount_paisa), 0) FROM fee_payments"),
    ("cashbook_entries", "SELECT COUNT(*), COALESCE(SUM(amount_paisa), 0) FROM cashbook_entries"),
    ("payslips", "SELECT COUNT(*), COALESCE(SUM(net_pay_paisa), 0) FROM payslips"),
)


def _discover_tables(conn) -> list[str]:
    rows = conn.execute(
        text(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename <> 'alembic_version' "
            "ORDER BY tablename"
        )
    ).all()
    return [str(r[0]) for r in rows]


def _fetch_counts_and_checksums(
    db_url: str,
) -> tuple[dict[str, int], dict[str, tuple[int, int]]]:
    engine = create_engine(db_url)
    try:
        with engine.connect() as conn:
            tables = _discover_tables(conn)
            counts = {
                table: int(conn.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar_one())
                for table in tables
            }
            checksums: dict[str, tuple[int, int]] = {}
            for table, query in FINANCIAL_CHECKSUM_QUERIES:
                if table in counts:
                    row = conn.execute(text(query)).one()
                    checksums[table] = (int(row[0]), int(row[1]))
            return counts, checksums
    finally:
        engine.dispose()


def _verify_approved_files(db_url: str, storage_root: Path) -> tuple[int, list[str]]:
    engine = create_engine(db_url)
    missing: list[str] = []
    checked = 0
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                text("SELECT storage_key FROM stored_files WHERE scan_status = 'approved'")
            ).all()
            for (storage_key,) in rows:
                checked += 1
                path = storage_root / "approved" / storage_key
                if not path.is_file():
                    missing.append(storage_key)
        return checked, missing
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify restored DB row counts, financial checksums, and approved files."
    )
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--restored-url", required=True)
    parser.add_argument("--storage-root", default="")
    args = parser.parse_args()

    started = time.monotonic()
    source_counts, source_checksums = _fetch_counts_and_checksums(args.source_url)
    restored_counts, restored_checksums = _fetch_counts_and_checksums(args.restored_url)

    all_tables = sorted(set(source_counts) | set(restored_counts))
    mismatches = [
        (t, source_counts.get(t, -1), restored_counts.get(t, -1))
        for t in all_tables
        if source_counts.get(t) != restored_counts.get(t)
    ]
    checksum_mismatches = [
        (t, source_checksums.get(t), restored_checksums.get(t))
        for t in sorted(set(source_checksums) | set(restored_checksums))
        if source_checksums.get(t) != restored_checksums.get(t)
    ]

    print(f"tables_verified={len(all_tables)}")
    for table in all_tables:
        if source_counts.get(table, 0) > 0 or restored_counts.get(table, 0) > 0:
            print(f"{table}: source={source_counts.get(table)} restored={restored_counts.get(table)}")

    for table, s_chk in source_checksums.items():
        r_chk = restored_checksums.get(table)
        print(f"checksum[{table}]: source={s_chk} restored={r_chk}")

    missing_files: list[str] = []
    if args.storage_root:
        checked, missing_files = _verify_approved_files(
            args.restored_url, Path(args.storage_root)
        )
        print(f"approved_files_checked={checked} missing={len(missing_files)}")

    elapsed = time.monotonic() - started
    print(f"verification_elapsed_seconds={elapsed:.2f}")

    if mismatches or checksum_mismatches or missing_files:
        print(
            f"Restore mismatch: table_mismatches={mismatches} "
            f"checksum_mismatches={checksum_mismatches} missing_files={missing_files}",
            file=sys.stderr,
        )
        return 1
    print("Restore verification passed across all domain tables and financial checksums.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
