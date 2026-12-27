"""Scanned register: upload, read, correct, verify, approve and commit.

Runs only against a disposable *_test database; see test_hybrid_flows_live.
Claude is replaced by a local server (claude_stub), so these prove the workflow,
not how well real handwriting is read.
"""

import asyncio
import base64
import io
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from PIL import Image
from pydantic import SecretStr
from pypdf import PdfWriter
from sqlalchemy import func, select, update

from tests.claude_stub import ClaudeStub, page, record
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school, school  # noqa: F401

from app.modules.files.models import AuditEvent
from app.modules.imports.models import OcrRegisterBatch, OcrRegisterPage, OcrRegisterRow
from app.modules.students.models import Enrolment, Student


def picture(kind: str = "JPEG", size=(600, 800), exif=None) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, kind, **({"exif": exif} if exif else {}))
    return out.getvalue()


def pdf(pages: int, password: str | None = None) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(300, 400)
    if password:
        writer.encrypt(password, algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def files(*items: tuple[str, bytes]) -> dict:
    return {
        "files": [
            {"filename": n, "content_base64": base64.b64encode(b).decode()} for n, b in items
        ]
    }


@pytest.fixture
def claude(world, school, monkeypatch, tmp_path):  # noqa: F811
    stub = ClaudeStub()
    stub.base = f"/schools/{school.sid}/imports/ocr"
    stub.storage = tmp_path
    monkeypatch.setenv("ANTHROPIC_BASE_URL", stub.url)
    world.app.state.settings.anthropic_api_key = SecretStr("test-key-not-real")
    world.app.state.settings.local_storage_root = str(tmp_path)
    yield stub
    stub.close()


async def students(world, school) -> int:  # noqa: F811
    async with world.db() as db:
        return await db.scalar(
            select(func.count()).where(Student.school_id == uuid.UUID(school.sid))
        )


async def staged(client, claude, *replies: dict, upload: dict | None = None) -> dict:
    """Upload and read every page; returns the scan."""
    claude.replies = list(replies)
    r = await client.post(claude.base, json=upload or files(("reg.jpg", picture())))
    assert r.status_code == 201, r.text
    scan = r.json()
    for p in scan["pages"]:
        r = await client.post(f"{claude.base}/{scan['id']}/pages/{p['page_number']}/read")
        assert r.status_code == 200, r.text
    return r.json()


ALI = record(admission_no="R-1", student_name="احمد علی", roll_no="۱۲", date_of_birth="2014-05-01")
SARA = record(admission_no="R-2", student_name="Sara Khan", roll_no="13")


async def test_scan_becomes_students_only_after_check_and_approval(world, school, claude) -> None:  # noqa: F811
    blurry = {**ALI, "unsure": ["admission_no", "date_of_birth"]}
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        scan = await staged(owner, claude, page(blurry, SARA))
        url = f"{claude.base}/{scan['id']}"
        ali, sara = scan["rows"]
        assert ali["corrected_json"]["student_name"] == "احمد علی"
        assert ali["corrected_json"]["roll_no"] == "12"  # Urdu digits
        assert ali["corrected_json"]["section"] == "Grade 7 Section A"  # from the page heading
        assert ali["unsure_fields"] == ["admission_no", "date_of_birth"]
        assert ali["errors"] == sara["errors"] == []
        assert "Year" in scan["year_options"] and "Section B" in scan["section_options"]

        # The real request: image, schema, and no pupil data from our side.
        sent = claude.requests[0]["body"]
        assert sent["model"] == "claude-opus-5-6"
        assert sent["messages"][0]["content"][0]["type"] == "image"
        assert sent["output_config"]["format"]["type"] == "json_schema"

        for step in ("approve", "commit"):
            assert (await owner.post(f"{url}/{step}")).status_code == 409
        fixed = {**ali["corrected_json"], "admission_no": "R-10"}
        for row, values in ((ali, fixed), (sara, sara["corrected_json"])):
            r = await owner.patch(
                f"{claude.base}/rows/{row['id']}", json={"corrected_json": values}
            )
            assert r.status_code == 200, r.text
        assert all(row["human_verified"] for row in r.json()["rows"])
        assert r.json()["rows"][0]["read_json"]["admission_no"] == "R-1"

        r = await owner.post(f"{url}/approve")
        assert (r.status_code, r.json()["status"]) == (200, "reviewed"), r.text
        assert await students(world, school) == 0
        # Approved rows are locked.
        r = await owner.patch(f"{claude.base}/rows/{ali['id']}", json={"corrected_json": fixed})
        assert r.status_code == 409

        first, second = await asyncio.gather(
            owner.post(f"{url}/commit"), owner.post(f"{url}/commit")
        )
        for r in (first, second):
            assert (r.status_code, r.json()["status"]) == (200, "committed"), r.text
            assert r.json()["committed_rows"] == 2
        assert (await owner.delete(url)).status_code == 409
    async with world.db() as db:
        sid = uuid.UUID(school.sid)
        found = (
            await db.execute(
                select(Student.admission_no, Student.full_name, Enrolment.section_id)
                .join(Enrolment, Enrolment.student_id == Student.id)
                .where(Student.school_id == sid)
                .order_by(Student.admission_no)
            )
        ).all()
        assert [tuple(map(str, f)) for f in found] == [
            ("R-10", "احمد علی", school.ids["a"]),
            ("R-2", "Sara Khan", school.ids["a"]),
        ]
        events = (
            await db.scalars(select(AuditEvent).where(AuditEvent.school_id == sid))
        ).all()
        actions = {e.action for e in events}
        assert {"ocr.uploaded", "ocr.page_read", "ocr.row_verified", "ocr.approved"} <= actions
        assert {"ocr.committed", "import.committed"} <= actions
        assert not any("Sara" in str(e.metadata_json) for e in events)


async def test_errors_and_duplicates_cannot_be_verified(world, school, claude) -> None:  # noqa: F811
    wrong = record(admission_no="R-3", student_name="Bilal", roll_no="13", section="Class 9")
    no_name = record(admission_no="R-2", roll_no="13")
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        scan = await staged(owner, claude, page(SARA, no_name, wrong))
        good, duplicate, section = scan["rows"]
        assert good["errors"] == []
        joined = "; ".join(duplicate["errors"])
        for text in ("student_name", "Duplicate admission_no", "Duplicate roll_no 13"):
            assert text in joined
        assert section["errors"][0].startswith("Unknown section: Class 9. Available sections:")
        r = await owner.patch(
            f"{claude.base}/rows/{duplicate['id']}",
            json={"corrected_json": duplicate["corrected_json"], "human_verified": True},
        )
        assert r.json()["rows"][1]["human_verified"] is False
        # A mistaken row can be removed and a missed one added.
        await owner.delete(f"{claude.base}/rows/{duplicate['id']}")
        r = await owner.post(
            f"{claude.base}/{scan['id']}/pages/1/rows",
            json={"admission_no": "R-9", "student_name": "Hina", "year": "Y", "section": "b", "roll_no": "1"},
        )
        assert [x["corrected_json"]["student_name"] for x in r.json()["rows"]] == [
            "Sara Khan",
            "Bilal",
            "Hina",
        ]
        assert r.json()["rows"][2]["errors"] == []


async def test_records_changed_after_approval_reopen_the_scan(world, school, claude) -> None:  # noqa: F811
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        scan = await staged(owner, claude, page(SARA))
        url = f"{claude.base}/{scan['id']}"
        row = scan["rows"][0]
        await owner.patch(
            f"{claude.base}/rows/{row['id']}", json={"corrected_json": row["corrected_json"]}
        )
        assert (await owner.post(f"{url}/approve")).status_code == 200
        async with world.db() as db:
            db.add(
                Student(school_id=uuid.UUID(school.sid), admission_no="R-2", full_name="Other")
            )
            await db.commit()
        r = await owner.post(f"{url}/commit")
        assert r.status_code == 409 and "changed after approval" in r.json()["detail"]
        again = (await owner.get(url)).json()
        assert again["status"] == "staged"
        assert "already exists" in again["rows"][0]["errors"][0]
    assert await students(world, school) == 1


async def test_pages_from_several_files_and_a_failed_page(world, school, claude) -> None:  # noqa: F811
    sideways = Image.Exif()
    sideways[0x0112] = 6
    upload = files(
        ("a.pdf", pdf(2)), ("b.PNG", picture("PNG")), ("c.jpeg", picture(size=(4000, 3000), exif=sideways))
    )
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        scan = await staged(
            owner,
            claude,
            page(SARA),
            page(),
            {"error": 400, "message": "Your credit balance is too low"},
            {"text": '{"year": "Ye', "stop": "max_tokens"},
            upload=upload,
        )
        url = f"{claude.base}/{scan['id']}"
        assert [p["status"] for p in scan["pages"]] == ["done", "done", "failed", "failed"]
        assert "no credit" in scan["pages"][2]["error"]
        assert "incomplete" in scan["pages"][3]["error"]
        kinds = [r["body"]["messages"][0]["content"][0] for r in claude.requests]
        assert [k["type"] for k in kinds] == ["image"] * 4
        assert {k["source"]["media_type"] for k in kinds} == {"image/jpeg"}
        # The sideways photo was turned upright and made smaller.
        shown = await owner.get(f"{url}/pages/4")
        assert shown.headers["content-type"] == "image/jpeg"
        assert Image.open(io.BytesIO(shown.content)).size == (1932, 2576)

        r = await owner.post(f"{url}/approve")
        assert "not been read yet: 3, 4" in r.json()["detail"]
        # A page that is already read is not paid for again.
        assert (await owner.post(f"{url}/pages/1/read")).status_code == 409
        claude.replies = [page(ALI)]
        r = await owner.post(f"{url}/pages/3/read")
        assert [x["page_number"] for x in r.json()["rows"]] == [1, 3]


async def test_bad_files_are_refused(world, school, claude) -> None:  # noqa: F811
    cases = [
        (("a.exe", b"MZ"), "Only JPG"),
        (("a.jpg", picture("PNG")), "does not match"),
        (("a.png", b"\x89PNG\r\n\x1a\nbroken"), "damaged"),
        (("a.pdf", b"%PDF-1.4 broken"), "damaged"),
        (("a.pdf", pdf(1, "secret")), "password"),
        (("a.pdf", pdf(31)), "at most 30"),
    ]
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        for item, text in cases:
            r = await owner.post(claude.base, json=files(item))
            assert r.status_code == 422 and text in r.json()["detail"], (item[0], r.text)
        world.app.state.settings.ocr_max_upload_bytes = 1000
        assert (await owner.post(claude.base, json=files(("a.jpg", picture())))).status_code == 413
        assert (await owner.get(claude.base)).json()["batches"] == []
    assert claude.requests == []


async def test_only_this_schools_student_managers_can_open_a_scan(world, school, claude) -> None:  # noqa: F811
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        scan = await staged(owner, claude, page(SARA))
        row = scan["rows"][0]
    url = f"{claude.base}/{scan['id']}"

    async def attempts(c, base: str) -> list[int]:
        one = f"{base}/{scan['id']}"
        calls = [
            c.get(one),
            c.get(f"{one}/pages/1"),
            c.post(f"{one}/pages/1/read"),
            c.post(f"{one}/approve"),
            c.post(f"{one}/commit"),
            c.delete(one),
            c.patch(f"{base}/rows/{row['id']}", json={"corrected_json": {}}),
            c.delete(f"{base}/rows/{row['id']}"),
        ]
        return [(await call).status_code for call in calls]

    async with world.client() as teacher:
        await school.sign_in(teacher, "t1")
        assert set(await attempts(teacher, claude.base)) == {403}
        assert (await teacher.get(claude.base)).status_code == 403
    async with world.client() as visitor:
        assert (await visitor.get(url)).status_code == 401
    async with world.operator() as op:
        today = datetime.now(UTC).date()
        other = await make_school(world, op, starts=today, ends=today + timedelta(days=90))
    async with world.client() as stranger:
        await other.sign_in(stranger, "owner")
        assert set(await attempts(stranger, f"/schools/{other.sid}/imports/ocr")) == {404}
        assert set(await attempts(stranger, claude.base)) == {403}
        mine = (await stranger.get(f"/schools/{other.sid}/imports/ocr")).json()
        assert mine["batches"] == []


async def test_discarded_and_expired_scans_are_erased(world, school, claude) -> None:  # noqa: F811
    def stored() -> list[Path]:
        return [p for p in claude.storage.rglob("*") if p.is_file()]

    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        first = await staged(owner, claude, page(SARA))
        second = await staged(owner, claude, page(SARA))
        assert len(stored()) == 2
        assert (await owner.delete(f"{claude.base}/{first['id']}")).status_code == 204
        assert len(stored()) == 1
        async with world.db() as db:
            await db.execute(
                update(OcrRegisterBatch)
                .where(OcrRegisterBatch.id == uuid.UUID(second["id"]))
                .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
            )
            await db.commit()
        assert (await owner.get(f"{claude.base}/{second['id']}")).status_code == 409
        assert (await owner.get(claude.base)).json()["batches"] == []
    assert stored() == []
    async with world.db() as db:
        for model in (OcrRegisterPage, OcrRegisterRow):
            left = select(func.count()).where(model.school_id == uuid.UUID(school.sid))
            assert await db.scalar(left) == 0


async def test_without_a_key_nothing_is_accepted_or_sent(world, school, claude) -> None:  # noqa: F811
    world.app.state.settings.anthropic_api_key = None
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        assert (await owner.get(claude.base)).json()["engine_ready"] is False
        r = await owner.post(claude.base, json=files(("a.jpg", picture())))
        assert r.status_code == 503
    assert claude.requests == []
