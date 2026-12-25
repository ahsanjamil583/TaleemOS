"""Compare row counts and approved storage files between source and restored databases."""

import argparse
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine, text

TABLES_TO_VERIFY = (
    "schools",
    "campuses",
    "roles",
    "memberships",
    "school_years",
    "sections",
    "school_settings",
    "stored_files",
    "audit_events",
    "export_jobs",
)


def _fetch_counts(db_url: str) -> dict[str, int]:
    engine = create_engine(db_url)
    try:
        with engine.connect() as conn:
            return {
                table: int(conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())
                for table in TABLES_TO_VERIFY
            }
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
    parser = argparse.ArgumentParser(description="Verify restored DB row counts and approved files.")
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--restored-url", required=True)
    parser.add_argument("--storage-root", default="")
    args = parser.parse_args()

    started = time.monotonic()
    source_counts = _fetch_counts(args.source_url)
    restored_counts = _fetch_counts(args.restored_url)

    mismatches = [
        (t, source_counts[t], restored_counts[t])
        for t in TABLES_TO_VERIFY
        if source_counts[t] != restored_counts[t]
    ]

    for table in TABLES_TO_VERIFY:
        print(f"{table}: source={source_counts[table]} restored={restored_counts[table]}")

    missing_files: list[str] = []
    if args.storage_root:
        checked, missing_files = _verify_approved_files(
            args.restored_url, Path(args.storage_root)
        )
        print(f"approved_files_checked={checked} missing={len(missing_files)}")

    elapsed = time.monotonic() - started
    print(f"verification_elapsed_seconds={elapsed:.2f}")

    if mismatches or missing_files:
        print(f"Restore mismatch: mismatches={mismatches} missing_files={missing_files}", file=sys.stderr)
        return 1
    print("Restore verification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
