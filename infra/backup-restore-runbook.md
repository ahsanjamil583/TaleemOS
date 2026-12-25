# TaleemOS Backup and Restoration Runbook

## 1. Backup Procedure (PostgreSQL + Private Storage)

1. Record backup start timestamp (UTC).
2. Create a compressed PostgreSQL custom-format dump:
   ```bash
   pg_dump "$DATABASE_URL" --format=custom --no-owner --no-acl -f "taleemos-backup-$(date -u +%Y%m%dT%H%M%SZ).dump"
   ```
3. Snapshot the private storage directory (`apps/api/storage/approved` and `apps/api/storage/exports`, excluding `quarantine/`).
4. Encrypt and store both artifacts off-host according to retention policy.

## 2. Isolated Restoration Rehearsal (External Delivery Disabled)

Never restore over a live database or enable outbound messaging/payment providers during a rehearsal.

1. Start an isolated disposable PostgreSQL database (or container) and set:
   ```bash
   EXTERNAL_DELIVERY_ENABLED=false
   ```
2. Restore the dump into the disposable database:
   ```bash
   createdb taleemos_restore
   pg_restore --dbname="$RESTORE_DATABASE_URL" --no-owner --no-acl taleemos-backup-*.dump
   ```
3. Restore the private storage snapshot into an isolated directory.
4. Run the row-count and file-integrity verification script:
   ```bash
   python apps/api/scripts/verify_restore_counts.py \
     --source-url "$DATABASE_URL" \
     --restored-url "$RESTORE_DATABASE_URL" \
     --storage-root ./storage_restored
   ```
5. Verify RLS and download permissions against the restored database:
   - Unscoped `SELECT * FROM campuses` as `taleemos_runtime` returns `0` rows.
   - Revoked `export_jobs` return `410 Gone` on `/exports/{id}/download`.
   - Rejected `stored_files` remain unavailable (`403`).
6. Record measured recovery time (RTO) and any unresolved gaps in the rehearsal log.
