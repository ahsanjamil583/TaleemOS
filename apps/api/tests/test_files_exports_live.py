"""Files, Portability Exports & Retention live regression tests."""

import base64
import io
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone

from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school

from app.modules.files.models import ExportJob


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
                "content_type": "image/png",
                "content_base64": base64.b64encode(png_bytes).decode("ascii"),
            },
        )
        assert up.status_code == 201
        fid = up.json()["id"]
        assert up.json()["scan_status"] == "approved"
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
        from sqlalchemy import select

        from app.modules.auth.service import get_identity_adapter
        from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, RolePermission, User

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
