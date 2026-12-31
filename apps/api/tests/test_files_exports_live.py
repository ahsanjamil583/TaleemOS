"""Files, Portability Exports, Data Export Wizard, Security & Retention live tests."""

import base64
import io
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.modules.auth.service import get_identity_adapter
from app.modules.files.models import ExportJob, StoredFile
from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, RolePermission, User
from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school


async def test_portability_export_idempotency_zip_security_and_files(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    run_tag = uuid.uuid4().hex[:8]

    async with world.operator() as op:
        s1 = await make_school(world, op, starts=today - timedelta(days=10), ends=today + timedelta(days=30))
        s2 = await make_school(world, op, starts=today - timedelta(days=10), ends=today + timedelta(days=30))
        sid1 = uuid.UUID(s1.sid)

    async with world.client() as owner1, world.client() as owner2:
        await signed_in(s1, owner1, "owner")
        await signed_in(s2, owner2, "owner")

        # 1. Missing Idempotency-Key rejected (422)
        missing = await owner1.post(f"/schools/{sid1}/exports")
        assert missing.status_code == 422

        # 2. Whitespace-only Idempotency-Key rejected (422)
        blank = await owner1.post(f"/schools/{sid1}/exports", headers={"Idempotency-Key": "   "})
        assert blank.status_code == 422

        # 3. Valid export creation returns metadata including created_by_name and file_size_bytes
        key1 = f"exp1-{run_tag}"
        r1 = await owner1.post(f"/schools/{sid1}/exports", headers={"Idempotency-Key": key1})
        assert r1.status_code == 201
        job1 = r1.json()
        assert job1["status"] == "completed"
        assert job1["file_size_bytes"] and job1["file_size_bytes"] > 0
        assert job1["created_by_name"]

        # 4. Same-key retry returns the exact same export without duplicating
        r1_dup = await owner1.post(f"/schools/{sid1}/exports", headers={"Idempotency-Key": key1})
        assert r1_dup.status_code == 201
        assert r1_dup.json()["id"] == job1["id"]

        # 5. Fresh key creates a genuinely new export
        key2 = f"exp2-{run_tag}"
        r2 = await owner1.post(f"/schools/{sid1}/exports", headers={"Idempotency-Key": key2})
        assert r2.status_code == 201
        job2 = r2.json()
        assert job2["id"] != job1["id"]

        listing = (await owner1.get(f"/schools/{sid1}/exports")).json()
        listed_ids = {j["id"] for j in listing}
        assert job1["id"] in listed_ids and job2["id"] in listed_ids

        # 6. Authorized download returns valid ZIP with manifest & school_export.json (no secrets)
        dl = await owner1.get(f"/schools/{sid1}/exports/{job1['id']}/download")
        assert dl.status_code == 200
        assert "application/zip" in dl.headers.get("content-type", "")
        with zipfile.ZipFile(io.BytesIO(dl.content), "r") as zf:
            names = set(zf.namelist())
            assert "manifest.json" in names
            assert "data/school_export.json" in names
            raw_text = (zf.read("manifest.json") + zf.read("data/school_export.json")).decode("utf-8").lower()
            for forbidden in ("password_hash", "session_token", "totp_secret", "csrf_token"):
                assert forbidden not in raw_text

        # 7. Cross-school download/export denied
        cross = await owner2.get(f"/schools/{sid1}/exports/{job1['id']}/download")
        assert cross.status_code in (403, 404)
        cross_list = await owner2.get(f"/schools/{sid1}/exports")
        assert cross_list.status_code == 403

        # 8. Revoke export -> file removed & download returns 410
        rev = await owner1.post(f"/schools/{sid1}/exports/{job1['id']}/revoke")
        assert rev.status_code == 200
        assert rev.json()["status"] == "revoked"
        assert rev.json()["file_size_bytes"] is None
        dl_rev = await owner1.get(f"/schools/{sid1}/exports/{job1['id']}/download")
        assert dl_rev.status_code == 410

        # 9. Expired export returns 410 on download
        async with world.db() as db:
            j2 = await db.get(ExportJob, uuid.UUID(job2["id"]))
            assert j2 is not None
            j2.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
            await db.commit()
        dl_exp = await owner1.get(f"/schools/{sid1}/exports/{job2['id']}/download")
        assert dl_exp.status_code == 410

        # 10. File upload (approved PNG) + download works independently
        png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
        up = await owner1.post(
            f"/schools/{sid1}/files",
            json={
                "filename": "note.png",
                "display_name": "Campus Notice",
                "category": "communications",
                "classification": "internal",
                "content_type": "image/png",
                "content_base64": base64.b64encode(png_bytes).decode("ascii"),
            },
        )
        assert up.status_code == 201
        fid = up.json()["id"]
        assert up.json()["scan_status"] == "approved"
        assert up.json()["malware_scan_status"] == "not_configured"
        dl_file = await owner1.get(f"/schools/{sid1}/files/{fid}")
        assert dl_file.status_code == 200
        assert dl_file.content == png_bytes

        # 11. Cross-school file download denied
        cross_file = await owner2.get(f"/schools/{sid1}/files/{fid}")
        assert cross_file.status_code in (403, 404)

        # 12. Rejected file (executable header disguised as PNG) cannot be downloaded
        bad_up = await owner1.post(
            f"/schools/{sid1}/files",
            json={
                "filename": "bad.png",
                "content_type": "image/png",
                "content_base64": base64.b64encode(b"MZ\x90\x00fake-exe").decode("ascii"),
            },
        )
        assert bad_up.status_code == 422
        assert bad_up.json()["scan_status"] == "rejected"
        bad_dl = await owner1.get(f"/schools/{sid1}/files/{bad_up.json()['id']}")
        assert bad_dl.status_code == 403

        # 13. Campus-scoped records.export staff cannot access school-wide exports
        campus_email = f"camp-exp-{run_tag}@example.test"
        async with world.db() as db:
            campus = await db.scalar(select(Campus).where(Campus.school_id == sid1))
            assert campus is not None
            role = Role(school_id=sid1, code=f"camp_exp_{run_tag}", name="Campus Exporter", is_system=False)
            db.add(role)
            await db.flush()
            db.add(RolePermission(school_id=sid1, role_id=role.id, permission_key="records.export"))
            u = User(
                email=campus_email,
                full_name="Campus Export Staff",
                password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
                account_state="active",
                email_verified_at=datetime.now(timezone.utc),
            )
            db.add(u)
            await db.flush()
            m = Membership(school_id=sid1, user_id=u.id, context_type="staff", status="active")
            db.add(m)
            await db.flush()
            db.add(RoleGrant(school_id=sid1, membership_id=m.id, role_id=role.id, campus_id=campus.id))
            await db.commit()

        async with world.client() as camp_user:
            r_login = await camp_user.post("/sessions", json={"identifier": campus_email, "password": "Pass12345!"})
            assert r_login.status_code == 200
            r_ctx = await camp_user.post("/sessions/context", json={"school_id": str(sid1), "context_type": "staff"})
            assert r_ctx.status_code == 200

            assert (await camp_user.post(f"/schools/{sid1}/exports", headers={"Idempotency-Key": f"ce-{run_tag}"})).status_code == 403
            assert (await camp_user.get(f"/schools/{sid1}/exports")).status_code == 403
            assert (await camp_user.get(f"/schools/{sid1}/exports/{job1['id']}/download")).status_code == 403
            assert (await camp_user.post(f"/schools/{sid1}/exports/{job1['id']}/revoke")).status_code == 403

        # 14. Financial document privacy: files.read + setup.manage CANNOT access financial_evidence!
        fin_up = await owner1.post(
            f"/schools/{sid1}/files",
            json={
                "filename": "receipt.png",
                "display_name": "Bank Receipt",
                "category": "payment_proofs",
                "classification": "financial_evidence",
                "content_type": "image/png",
                "content_base64": base64.b64encode(png_bytes).decode("ascii"),
            },
        )
        assert fin_up.status_code == 201
        fin_fid = fin_up.json()["id"]

        gen_email = f"gen-files-{run_tag}@example.test"
        async with world.db() as db:
            grole = Role(school_id=sid1, code=f"gen_files_{run_tag}", name="General Files Admin", is_system=False)
            db.add(grole)
            await db.flush()
            db.add(RolePermission(school_id=sid1, role_id=grole.id, permission_key="files.read"))
            db.add(RolePermission(school_id=sid1, role_id=grole.id, permission_key="setup.manage"))
            gu = User(
                email=gen_email,
                full_name="General Files Staff",
                password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
                account_state="active",
                email_verified_at=datetime.now(timezone.utc),
            )
            db.add(gu)
            await db.flush()
            gm = Membership(school_id=sid1, user_id=gu.id, context_type="staff", status="active")
            db.add(gm)
            await db.flush()
            db.add(RoleGrant(school_id=sid1, membership_id=gm.id, role_id=grole.id, campus_id=None))
            await db.commit()

        async with world.client() as gen_user:
            assert (await gen_user.post("/sessions", json={"identifier": gen_email, "password": "Pass12345!"})).status_code == 200
            assert (await gen_user.post("/sessions/context", json={"school_id": str(sid1), "context_type": "staff"})).status_code == 200
            # Can download general file
            assert (await gen_user.get(f"/schools/{sid1}/files/{fid}")).status_code == 200
            # CANNOT download or inspect details of financial_evidence
            assert (await gen_user.get(f"/schools/{sid1}/files/{fin_fid}")).status_code == 403
            assert (await gen_user.get(f"/schools/{sid1}/files/{fin_fid}/details")).status_code == 403
            # Financial evidence is omitted from browse listing
            b_ids = {item["id"] for item in (await gen_user.get(f"/schools/{sid1}/files/browse")).json()["items"]}
            assert fid in b_ids
            assert fin_fid not in b_ids

        # 15. File Manager: overview, metadata edit, archive/restore, guarded delete
        ov = await owner1.get(f"/schools/{sid1}/files/overview")
        assert ov.status_code == 200
        assert ov.json()["total_files"] >= 2
        assert ov.json()["malware_scanner_backend"] == "none"

        patched = await owner1.patch(
            f"/schools/{sid1}/files/{fid}",
            json={"display_name": "Updated Campus Notice", "category": "academics"},
        )
        assert patched.status_code == 200
        assert patched.json()["display_name"] == "Updated Campus Notice"
        assert patched.json()["category"] == "academics"

        arch = await owner1.post(f"/schools/{sid1}/files/{fid}/archive", json={"reason": "Old term"})
        assert arch.status_code == 200
        assert arch.json()["archived_at"] is not None

        rest = await owner1.post(f"/schools/{sid1}/files/{fid}/restore")
        assert rest.status_code == 200
        assert rest.json()["archived_at"] is None

        # Financial evidence deletion is strictly blocked (409)
        del_fin = await owner1.delete(f"/schools/{sid1}/files/{fin_fid}")
        assert del_fin.status_code == 409

        # 16. Data Export Wizard (CSV ZIP with manifest checksums)
        ds_resp = await owner1.get(f"/schools/{sid1}/exports/datasets")
        assert ds_resp.status_code == 200
        ds_keys = [d["key"] for d in ds_resp.json()]
        assert "students" in ds_keys

        wiz = await owner1.post(
            f"/schools/{sid1}/exports/data",
            headers={"Idempotency-Key": f"wiz-{run_tag}"},
            json={"export_name": "Students Backup", "datasets": ["students"], "export_format": "csv"},
        )
        assert wiz.status_code == 201
        wiz_job = wiz.json()
        assert wiz_job["export_type"] == "custom_data_export"
        wiz_dl = await owner1.get(f"/schools/{sid1}/exports/{wiz_job['id']}/download")
        assert wiz_dl.status_code == 200
        with zipfile.ZipFile(io.BytesIO(wiz_dl.content), "r") as zf:
            znames = set(zf.namelist())
            assert "manifest.json" in znames
            assert "data/students.csv" in znames

        # 17. Retention policy disabled by default: UNARCHIVED active docs are protected!
        pol = await owner1.put(
            f"/schools/{sid1}/retention/stored_files",
            json={"retention_days": 1, "is_enabled": False},
        )
        assert pol.status_code == 200
        assert pol.json()["is_enabled"] is False

        # Backdate both unarchived files so they are older than 1 day
        async with world.db() as db:
            for target_id in (fid, fin_fid):
                sf = await db.get(StoredFile, uuid.UUID(target_id))
                assert sf is not None
                sf.created_at = datetime.now(timezone.utc) - timedelta(days=10)
            await db.commit()

        # Unarchived active file must be PROTECTED (not a candidate)
        prev_active = await owner1.get(f"/schools/{sid1}/retention/stored_files/preview")
        assert prev_active.status_code == 200
        assert prev_active.json()["candidates_count"] == 0
        assert prev_active.json()["protected_count"] >= 2

        run_active = await owner1.post(f"/schools/{sid1}/retention/stored_files/run")
        assert run_active.status_code == 200
        assert run_active.json()["cleaned_count"] == 0
        assert run_active.json()["skipped_count"] >= 2

        # Archive the general file -> NOW it becomes eligible for two-phase cleanup
        assert (await owner1.post(f"/schools/{sid1}/files/{fid}/archive", json={"reason": "Ready for retention"})).status_code == 200

        prev_arch = await owner1.get(f"/schools/{sid1}/retention/stored_files/preview")
        assert prev_arch.status_code == 200
        assert prev_arch.json()["candidates_count"] >= 1
        assert prev_arch.json()["protected_count"] >= 1

        run_res = await owner1.post(f"/schools/{sid1}/retention/stored_files/run")
        assert run_res.status_code == 200
        assert run_res.json()["cleaned_count"] >= 1
        assert run_res.json()["skipped_count"] >= 1

        # Activity history returns recorded events
        act = await owner1.get(f"/schools/{sid1}/files-activity")
        assert act.status_code == 200
        assert act.json()["total"] >= 1

        # 18. Payroll vs. Finance separation + Export download permission revalidation
        # Insert a payroll file directly (source_module='payroll', category='payroll')
        pay_fid = uuid.uuid4()
        async with world.db() as db:
            db.add(
                StoredFile(
                    id=pay_fid,
                    school_id=sid1,
                    original_filename="salary-sheet.pdf",
                    display_name="Salary Sheet",
                    storage_key=f"{sid1}/{pay_fid}.bin",
                    declared_content_type="application/pdf",
                    detected_content_type="application/pdf",
                    size_bytes=123,
                    sha256_hex="0" * 64,
                    category="payroll",
                    classification="financial_evidence",
                    source_module="payroll",
                    scan_status="approved",
                )
            )
            await db.commit()

        # Owner creates a custom export containing payroll_payslips
        pay_wiz = await owner1.post(
            f"/schools/{sid1}/exports/data",
            headers={"Idempotency-Key": f"pwiz-{run_tag}"},
            json={"export_name": "Payroll Export", "datasets": ["payroll_payslips"], "export_format": "csv"},
        )
        assert pay_wiz.status_code == 201
        pay_export_id = pay_wiz.json()["id"]

        # Create accountant with fees.collect + files.read + setup.manage + records.export (NO payroll.read)
        acc_email = f"acc-nopay-{run_tag}@example.test"
        async with world.db() as db:
            arole = Role(school_id=sid1, code=f"acc_nopay_{run_tag}", name="Accountant No Payroll", is_system=False)
            db.add(arole)
            await db.flush()
            for pk in ("fees.collect", "files.read", "setup.manage", "records.export"):
                db.add(RolePermission(school_id=sid1, role_id=arole.id, permission_key=pk))
            au = User(
                email=acc_email,
                full_name="Accountant No Payroll",
                password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
                account_state="active",
                email_verified_at=datetime.now(timezone.utc),
            )
            db.add(au)
            await db.flush()
            am = Membership(school_id=sid1, user_id=au.id, context_type="staff", status="active")
            db.add(am)
            await db.flush()
            db.add(RoleGrant(school_id=sid1, membership_id=am.id, role_id=arole.id, campus_id=None))
            await db.commit()

        async with world.client() as acc_user:
            assert (await acc_user.post("/sessions", json={"identifier": acc_email, "password": "Pass12345!"})).status_code == 200
            assert (await acc_user.post("/sessions/context", json={"school_id": str(sid1), "context_type": "staff"})).status_code == 200

            # Accountant CAN access general finance payment proof, CANNOT access payroll file
            assert (await acc_user.get(f"/schools/{sid1}/files/{fin_fid}")).status_code == 200
            assert (await acc_user.get(f"/schools/{sid1}/files/{pay_fid}")).status_code == 403
            assert (await acc_user.get(f"/schools/{sid1}/files/{pay_fid}/details")).status_code == 403

            # Accountant with records.export CANNOT download or list the payroll export ZIP!
            assert (await acc_user.get(f"/schools/{sid1}/exports/{pay_export_id}/download")).status_code == 403
            listed_ids = {j["id"] for j in (await acc_user.get(f"/schools/{sid1}/exports")).json()}
            assert pay_export_id not in listed_ids

        # 19. Export revocation uses durable StorageCleanupJob (two-phase cleanup)
        from app.modules.files.models import StorageCleanupJob

        rev_wiz = await owner1.post(f"/schools/{sid1}/exports/{pay_export_id}/revoke")
        assert rev_wiz.status_code == 200
        assert rev_wiz.json()["status"] == "revoked"
        async with world.db() as db:
            cjob = await db.scalar(
                select(StorageCleanupJob).where(
                    StorageCleanupJob.school_id == sid1,
                    StorageCleanupJob.target_type == "export_job",
                    StorageCleanupJob.target_id == uuid.UUID(pay_export_id),
                )
            )
            assert cjob is not None
            assert cjob.status == "completed"

        # 20. Finance payment-proof upload respects malware_scan_required=True
        from fastapi import HTTPException
        from app.core.tenancy import TenantContext
        from app.modules.finance import schemas as fin_s
        from app.modules.finance.submissions import store_finance_file

        prev_req = world.app.state.settings.malware_scan_required
        world.app.state.settings.malware_scan_required = True
        try:
            async with world.db() as db:
                qr_body = fin_s.PaymentQRCode(
                    filename="qr.png",
                    content_type="image/png",
                    content_base64=base64.b64encode(png_bytes).decode("ascii"),
                )
                actor_ctx = TenantContext(
                    school_id=sid1,
                    user_id=uuid.UUID(s1.ids["owner"]) if "owner" in s1.ids else uuid.uuid4(),
                    membership_id=uuid.uuid4(),
                    context_type="staff",
                )
                try:
                    await store_finance_file(db, actor_ctx, world.app.state.settings, qr_body)
                    raise AssertionError("Expected 503 when mandatory AV scanner is unavailable")
                except HTTPException as exc:
                    assert exc.status_code == 503
        finally:
            world.app.state.settings.malware_scan_required = prev_req

        # 21. Campus-scoped payroll.read: denied on school-wide payroll file & school-wide payroll export
        from pathlib import Path

        from app.modules.files.retention import retry_pending_cleanup_jobs

        camp_pay_email = f"camp-pay-{run_tag}@example.test"
        camp_pay_fid = uuid.uuid4()
        async with world.db() as db:
            campus = await db.scalar(select(Campus).where(Campus.school_id == sid1))
            assert campus is not None
            # School-wide export with payroll_payslips
            # Create a second campus-assigned payroll file so we can verify own-campus access succeeds
            p_bytes = b"%PDF-1.4\n%fake\n"
            p_path = Path(world.app.state.settings.local_storage_root) / "approved" / str(sid1) / f"{camp_pay_fid}.bin"
            p_path.parent.mkdir(parents=True, exist_ok=True)
            p_path.write_bytes(p_bytes)
            db.add(
                StoredFile(
                    id=camp_pay_fid,
                    school_id=sid1,
                    original_filename="campus-payroll.pdf",
                    display_name="Campus Payroll",
                    storage_key=f"{sid1}/{camp_pay_fid}.bin",
                    declared_content_type="application/pdf",
                    detected_content_type="application/pdf",
                    size_bytes=len(p_bytes),
                    sha256_hex="1" * 64,
                    category="payroll",
                    classification="financial_evidence",
                    source_module="payroll",
                    campus_id=campus.id,
                    scan_status="approved",
                )
            )
            cprole = Role(school_id=sid1, code=f"camp_pay_{run_tag}", name="Campus Payroll", is_system=False)
            db.add(cprole)
            await db.flush()
            # School-wide records.export + school-wide files.read, BUT campus-scoped payroll.read!
            export_role = Role(school_id=sid1, code=f"wide_{run_tag}", name="School exports", is_system=False)
            db.add(export_role)
            await db.flush()
            db.add(RolePermission(school_id=sid1, role_id=export_role.id, permission_key="records.export"))
            db.add(RolePermission(school_id=sid1, role_id=export_role.id, permission_key="files.read"))
            db.add(RolePermission(school_id=sid1, role_id=cprole.id, permission_key="payroll.read"))
            cpu = User(
                email=camp_pay_email,
                full_name="Campus Payroll Staff",
                password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
                account_state="active",
                email_verified_at=datetime.now(timezone.utc),
            )
            db.add(cpu)
            await db.flush()
            cpm = Membership(school_id=sid1, user_id=cpu.id, context_type="staff", status="active")
            db.add(cpm)
            await db.flush()
            db.add(RoleGrant(school_id=sid1, membership_id=cpm.id, role_id=export_role.id))
            payroll_grant = RoleGrant(school_id=sid1, membership_id=cpm.id, role_id=cprole.id, campus_id=campus.id)
            db.add(payroll_grant)
            await db.commit()

        # Create a fresh non-revoked payroll export
        pay_wiz2 = await owner1.post(
            f"/schools/{sid1}/exports/data",
            headers={"Idempotency-Key": f"pwiz2-{run_tag}"},
            json={"export_name": "Payroll Export 2", "datasets": ["payroll_payslips"], "export_format": "csv"},
        )
        assert pay_wiz2.status_code == 201
        pay_export_id2 = pay_wiz2.json()["id"]

        async with world.client() as cp_user:
            assert (await cp_user.post("/sessions", json={"identifier": camp_pay_email, "password": "Pass12345!"})).status_code == 200
            assert (await cp_user.post("/sessions/context", json={"school_id": str(sid1), "context_type": "staff"})).status_code == 200
            # Own-campus payroll file ALLOWED (200)
            assert (await cp_user.get(f"/schools/{sid1}/files/{camp_pay_fid}")).status_code == 200
            # School-wide/unassigned payroll file DENIED (403) — fail closed on campus scope
            assert (await cp_user.get(f"/schools/{sid1}/files/{pay_fid}")).status_code == 403
            # School-wide archived payroll export DENIED (403) — requires school-wide payroll.read
            assert (await cp_user.get(f"/schools/{sid1}/exports/{pay_export_id2}/download")).status_code == 403

            exports_url = f"/schools/{sid1}/exports"
            options = await cp_user.get(f"{exports_url}/datasets")
            assert options.status_code == 200
            assert "payroll_payslips" not in {item["key"] for item in options.json()}
            payload = {"export_name": "Scoped payroll", "datasets": ["payroll_payslips"], "export_format": "csv"}
            headers = {"Idempotency-Key": f"scope-{run_tag}"}
            assert (await cp_user.post(f"{exports_url}/data", json=payload, headers=headers)).status_code == 403
            listing = await cp_user.get(exports_url)
            assert listing.status_code == 200 and pay_export_id2 not in {j["id"] for j in listing.json()}

            # A school-wide grant enables creation, but cached retries must respect later restrictions.
            async with world.db() as db:
                grant = await db.get(RoleGrant, payroll_grant.id)
                grant.campus_id = None
                await db.commit()
            options = await cp_user.get(f"{exports_url}/datasets")
            assert "payroll_payslips" in {item["key"] for item in options.json()}
            created = await cp_user.post(f"{exports_url}/data", json=payload, headers=headers)
            assert created.status_code == 201
            for section, subject in [(uuid.UUID(s1.ids["a"]), None), (None, uuid.UUID(s1.ids["maths"]))]:
                async with world.db() as db:
                    grant = await db.get(RoleGrant, payroll_grant.id)
                    grant.campus_id = campus.id
                    grant.section_id = section
                    grant.subject_id = subject
                    await db.commit()
                assert (await cp_user.get(f"/schools/{sid1}/files/{camp_pay_fid}")).status_code == 403
                assert (await cp_user.post(f"{exports_url}/data", json=payload, headers=headers)).status_code == 403
                assert (await cp_user.get(f"{exports_url}/{created.json()['id']}/download")).status_code == 403

        # 22. Retry recovery for previously failed/interrupted StorageCleanupJob
        retry_fid = uuid.uuid4()
        retry_path = Path(world.app.state.settings.local_storage_root) / "approved" / str(sid1) / f"{retry_fid}.bin"
        retry_path.parent.mkdir(parents=True, exist_ok=True)
        retry_path.write_bytes(b"stale-data")
        async with world.db() as db:
            db.add(
                StoredFile(
                    id=retry_fid,
                    school_id=sid1,
                    original_filename="stale.txt",
                    display_name="Stale",
                    storage_key=f"{sid1}/{retry_fid}.bin",
                    declared_content_type="text/plain",
                    detected_content_type="text/plain",
                    size_bytes=10,
                    sha256_hex="2" * 64,
                    category="general",
                    classification="internal",
                    source_module="files",
                    scan_status="approved",
                    cleanup_status="cleanup_failed",
                )
            )
            failed_cj = StorageCleanupJob(
                school_id=sid1,
                target_type="stored_file",
                target_id=retry_fid,
                storage_key=f"{sid1}/{retry_fid}.bin",
                storage_bucket="approved",
                status="failed",
                attempts=1,
                max_attempts=5,
                next_attempt_at=datetime.now(timezone.utc) - timedelta(minutes=1),
                last_error="Simulated transient IO error",
            )
            db.add(failed_cj)
            await db.commit()
            failed_cj_id = failed_cj.id

        r_stats = await retry_pending_cleanup_jobs(
            world.app.state.db_session_factory,
            storage_root=Path(world.app.state.settings.local_storage_root),
            enforce_runtime_role=world.app.state.settings.enforce_runtime_role,
        )
        assert r_stats["cleaned"] >= 1
        assert not retry_path.exists()
        async with world.db() as db:
            recovered = await db.get(StorageCleanupJob, failed_cj_id)
            assert recovered is not None
            assert recovered.status == "completed"
            rec_file = await db.get(StoredFile, retry_fid)
            assert rec_file is not None
            assert rec_file.cleanup_status == "cleaned"

        # 23. Immediate guarded two-phase delete hides file, blocks download/edit/archive/restore, preserves activity
        del_up = await owner1.post(
            f"/schools/{sid1}/files",
            json={
                "filename": "temp-logo.png",
                "display_name": "temp-logo.png",
                "category": "branding",
                "classification": "internal",
                "content_type": "image/png",
                "content_base64": base64.b64encode(png_bytes).decode("ascii"),
            },
        )
        assert del_up.status_code == 201
        del_fid = del_up.json()["id"]

        del_res = await owner1.delete(f"/schools/{sid1}/files/{del_fid}")
        assert del_res.status_code == 200
        assert del_res.json()["cleanup_status"] == "cleaned"

        # Hidden from active file lists immediately
        browse_ids = {item["id"] for item in (await owner1.get(f"/schools/{sid1}/files/browse")).json()["items"]}
        list_ids = {item["id"] for item in (await owner1.get(f"/schools/{sid1}/files")).json()}
        assert del_fid not in browse_ids
        assert del_fid not in list_ids

        # Download/preview -> 410, Edit/archive/restore -> 409
        assert (await owner1.get(f"/schools/{sid1}/files/{del_fid}")).status_code == 410
        assert (await owner1.get(f"/schools/{sid1}/files/{del_fid}?inline=true")).status_code == 410
        assert (await owner1.patch(f"/schools/{sid1}/files/{del_fid}", json={"display_name": "Nope"})).status_code == 409
        assert (await owner1.post(f"/schools/{sid1}/files/{del_fid}/archive", json={})).status_code == 409
        assert (await owner1.post(f"/schools/{sid1}/files/{del_fid}/restore")).status_code == 409

        # A file still in pending_cleanup is also hidden and blocked
        async with world.db() as db:
            pending_sf = StoredFile(
                id=uuid.uuid4(),
                school_id=sid1,
                original_filename="pending.png",
                display_name="pending.png",
                storage_key=f"{sid1}/{uuid.uuid4()}.bin",
                declared_content_type="image/png",
                detected_content_type="image/png",
                size_bytes=10,
                sha256_hex="3" * 64,
                category="general",
                classification="internal",
                source_module="files",
                scan_status="approved",
                cleanup_status="pending_cleanup",
            )
            db.add(pending_sf)
            await db.commit()
            pend_id = str(pending_sf.id)

        browse_ids2 = {item["id"] for item in (await owner1.get(f"/schools/{sid1}/files/browse")).json()["items"]}
        assert pend_id not in browse_ids2
        assert (await owner1.get(f"/schools/{sid1}/files/{pend_id}")).status_code == 410
        assert (await owner1.patch(f"/schools/{sid1}/files/{pend_id}", json={"display_name": "Blocked"})).status_code == 409
