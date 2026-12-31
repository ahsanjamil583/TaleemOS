"""Parent & Staff Portal Forms integration live tests (Phases 1–5)."""

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.modules.auth.service import get_identity_adapter
from app.modules.forms.models import CustomFormDefinition
from app.modules.forms.portal_service import send_form_publication_notice
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Membership, Role, RoleGrant, RolePermission, User
from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school


async def test_parent_and_staff_portal_forms_end_to_end(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    tag = uuid.uuid4().hex[:8]

    async with world.operator() as op:
        s1 = await make_school(world, op, starts=today - timedelta(days=10), ends=today + timedelta(days=30))
        sid = uuid.UUID(s1.sid)
        sec_id = uuid.UUID(s1.ids["a"])

    # Create 2 children, 2 verified guardians for child1 (father & mother), 1 verified for child2, 1 unverified
    g1_email = f"father-{tag}@example.test"
    g2_email = f"mother-{tag}@example.test"
    staff_ok_email = f"teacher-ok-{tag}@example.test"
    staff_no_email = f"acct-no-{tag}@example.test"
    pw = "Pass12345!"
    pw_hash = get_identity_adapter(world.app.state.settings).hash_password(pw)
    now = datetime.now(timezone.utc)

    async with world.db() as db:
        sec = await db.get(Section, sec_id)
        assert sec is not None

        c1 = Student(school_id=sid, admission_no=f"A-{tag}", full_name="Ahmed Khan", current_status="active")
        c2 = Student(school_id=sid, admission_no=f"F-{tag}", full_name="Fatima Khan", current_status="active")
        db.add_all([c1, c2])
        await db.flush()
        db.add(Enrolment(school_id=sid, student_id=c1.id, section_id=sec.id, school_year_id=sec.school_year_id, roll_no="1", status="active", starts_on=today - timedelta(days=5)))
        db.add(Enrolment(school_id=sid, student_id=c2.id, section_id=sec.id, school_year_id=sec.school_year_id, roll_no="2", status="active", starts_on=today - timedelta(days=5)))

        u_g1 = User(email=g1_email, full_name="Father Khan", password_hash=pw_hash, account_state="active", email_verified_at=now)
        u_g2 = User(email=g2_email, full_name="Mother Khan", password_hash=pw_hash, account_state="active", email_verified_at=now)
        db.add_all([u_g1, u_g2])
        await db.flush()

        m_g1 = Membership(school_id=sid, user_id=u_g1.id, context_type="guardian", status="active")
        m_g2 = Membership(school_id=sid, user_id=u_g2.id, context_type="guardian", status="active")
        db.add_all([m_g1, m_g2])
        await db.flush()

        g1 = Guardian(school_id=sid, user_id=u_g1.id, membership_id=m_g1.id, full_name="Father Khan", status="active")
        g2 = Guardian(school_id=sid, user_id=u_g2.id, membership_id=m_g2.id, full_name="Mother Khan", status="active")
        db.add_all([g1, g2])
        await db.flush()

        # Father linked to BOTH Ahmed and Fatima; Mother linked to Ahmed only
        db.add(StudentGuardianLink(school_id=sid, student_id=c1.id, guardian_id=g1.id, relationship_type="father", verification_status="verified", verified_at=now))
        db.add(StudentGuardianLink(school_id=sid, student_id=c2.id, guardian_id=g1.id, relationship_type="father", verification_status="verified", verified_at=now))
        db.add(StudentGuardianLink(school_id=sid, student_id=c1.id, guardian_id=g2.id, relationship_type="mother", verification_status="verified", verified_at=now))

        # Existing published School Transport Survey 2026-27 V2 (inserted directly — NO republication!)
        owner_u = await db.scalar(select(User).join(Membership, Membership.user_id == User.id).where(Membership.school_id == sid, Membership.context_type == "staff").limit(1))
        assert owner_u is not None
        survey = CustomFormDefinition(
            school_id=sid,
            form_key=f"transport_survey_{tag}",
            title="School Transport Survey 2026-27",
            description="Existing published parent survey",
            category="survey",
            status="published",
            audience_type="parents",
            audience_config={},
            response_policy="one_per_student",
            allow_edit_until_close=True,
            is_active=True,
            version=2,
            created_by_user_id=owner_u.id,
            published_at=now - timedelta(days=1),
            fields_json=[
                {"key": "needs_bus", "label": "Requires transportation?", "field_type": "boolean", "required": True},
                {"key": "pickup", "label": "Pickup location", "field_type": "short_text", "required": False},
                {"key": "notes", "label": "Comments", "field_type": "long_text", "required": False},
            ],
        )
        # Draft and scheduled forms
        draft_form = CustomFormDefinition(
            school_id=sid,
            form_key=f"draft_{tag}",
            title="Hidden Draft Form",
            status="draft",
            audience_type="parents",
            is_active=True,
            version=1,
            created_by_user_id=owner_u.id,
            fields_json=[{"key": "q1", "label": "Q1", "field_type": "short_text", "required": False}],
        )
        sched_form = CustomFormDefinition(
            school_id=sid,
            form_key=f"sched_{tag}",
            title="Tomorrow Scheduled Form",
            status="scheduled",
            audience_type="parents",
            opens_at=now + timedelta(days=1),
            is_active=True,
            version=1,
            created_by_user_id=owner_u.id,
            fields_json=[{"key": "q1", "label": "Q1", "field_type": "short_text", "required": True}],
        )
        db.add_all([survey, draft_form, sched_form])

        # Staff roles: one targeted, one untargeted (NEITHER has forms.read!)
        r_target = Role(school_id=sid, code=f"t_target_{tag}", name="Targeted Teacher", is_system=False)
        r_other = Role(school_id=sid, code=f"t_other_{tag}", name="Other Staff", is_system=False)
        db.add_all([r_target, r_other])
        await db.flush()
        db.add(RolePermission(school_id=sid, role_id=r_target.id, permission_key="attendance.submit"))

        u_ok = User(email=staff_ok_email, full_name="Eligible Teacher", password_hash=pw_hash, account_state="active", email_verified_at=now)
        u_no = User(email=staff_no_email, full_name="Ineligible Staff", password_hash=pw_hash, account_state="active", email_verified_at=now)
        db.add_all([u_ok, u_no])
        await db.flush()

        m_ok = Membership(school_id=sid, user_id=u_ok.id, context_type="staff", status="active")
        m_no = Membership(school_id=sid, user_id=u_no.id, context_type="staff", status="active")
        db.add_all([m_ok, m_no])
        await db.flush()

        db.add(RoleGrant(school_id=sid, membership_id=m_ok.id, role_id=r_target.id, campus_id=None))
        db.add(RoleGrant(school_id=sid, membership_id=m_no.id, role_id=r_other.id, campus_id=None))

        staff_form = CustomFormDefinition(
            school_id=sid,
            form_key=f"staff_fb_{tag}",
            title="Teacher Feedback Form",
            status="published",
            audience_type="staff",
            audience_config={"role_codes": [f"t_target_{tag}"]},
            response_policy="one_per_recipient",
            is_active=True,
            version=1,
            created_by_user_id=owner_u.id,
            published_at=now,
            fields_json=[{"key": "rating", "label": "Satisfaction", "field_type": "rating", "required": True, "min_value": 1, "max_value": 5}],
        )
        db.add(staff_form)
        await db.commit()

        c1_id, c2_id = str(c1.id), str(c2.id)
        survey_id, sched_id, staff_form_id = str(survey.id), str(sched_form.id), str(staff_form.id)

    # 1. Parent (Father) signs in -> existing survey appears automatically, draft hidden, scheduled blocked
    async with world.client() as father, world.client() as mother, world.client() as owner:
        await signed_in(s1, owner, "owner")
        assert (await father.post("/sessions", json={"identifier": g1_email, "password": pw})).status_code == 200
        assert (await father.post("/sessions/context", json={"school_id": str(sid), "context_type": "guardian"})).status_code == 200

        f_c1 = (await father.get(f"/schools/{sid}/forms/my-forms?student_id={c1_id}")).json()
        f_ids = {f["id"] for f in f_c1}
        assert survey_id in f_ids
        assert sched_id in f_ids
        assert all(f["title"] != "Hidden Draft Form" for f in f_c1)

        sched_item = next(f for f in f_c1 if f["id"] == sched_id)
        assert sched_item["portal_status"] == "scheduled"
        assert sched_item["can_submit"] is False
        assert (await father.post(f"/schools/{sid}/forms/definitions/{sched_id}/submit", json={"subject_id": c1_id, "answers": {"q1": "hi"}})).status_code == 409

        # Wrong expected_version rejected (409)
        assert (
            await father.post(
                f"/schools/{sid}/forms/definitions/{survey_id}/submit",
                json={"subject_id": c1_id, "expected_version": 1, "answers": {"needs_bus": True}},
            )
        ).status_code == 409

        # Submit for Child 1 (Ahmed)
        sub1 = await father.post(
            f"/schools/{sid}/forms/definitions/{survey_id}/submit",
            headers={"Idempotency-Key": f"sub-{tag}"},
            json={"subject_id": c1_id, "expected_version": 2, "answers": {"needs_bus": True, "pickup": "Model Town"}},
        )
        assert sub1.status_code == 200

        # Child 1 is now submitted; Child 2 (Fatima) stays pending!
        c1_after = next(f for f in (await father.get(f"/schools/{sid}/forms/my-forms?student_id={c1_id}")).json() if f["id"] == survey_id)
        c2_after = next(f for f in (await father.get(f"/schools/{sid}/forms/my-forms?student_id={c2_id}")).json() if f["id"] == survey_id)
        assert c1_after["portal_status"] == "submitted"
        assert c1_after["my_submission"]["answers_json"]["pickup"] == "Model Town"
        assert c2_after["portal_status"] == "pending"
        assert c2_after["can_submit"] is True

        # Mother signs in for Ahmed -> sees already_submitted_for_student=True, NO private answers leaked!
        assert (await mother.post("/sessions", json={"identifier": g2_email, "password": pw})).status_code == 200
        assert (await mother.post("/sessions/context", json={"school_id": str(sid), "context_type": "guardian"})).status_code == 200
        m_c1 = next(f for f in (await mother.get(f"/schools/{sid}/forms/my-forms?student_id={c1_id}")).json() if f["id"] == survey_id)
        assert m_c1["portal_status"] == "submitted"
        assert m_c1["already_submitted_for_student"] is True
        assert m_c1["can_submit"] is False
        assert m_c1["my_submission"] is None
        # Duplicate submission blocked (409)
        assert (await mother.post(f"/schools/{sid}/forms/definitions/{survey_id}/submit", json={"subject_id": c1_id, "answers": {"needs_bus": False}})).status_code == 409
        # Mother denied access to Fatima (unrelated child) -> 403
        assert (await mother.get(f"/schools/{sid}/forms/my-forms?student_id={c2_id}")).status_code == 403

        # Owner checks audience preview, pending recipients & sends reminders (only Fatima remains!)
        prev = (await owner.get(f"/schools/{sid}/forms/definitions/{survey_id}/audience-preview")).json()
        assert prev["eligible_students"] == 2
        assert prev["submitted_count"] == 1
        assert prev["pending_count"] == 1

        pending = (await owner.get(f"/schools/{sid}/forms/definitions/{survey_id}/pending-recipients")).json()
        assert len(pending) == 1
        assert pending[0]["student_name"] == "Fatima Khan"

        rem = (await owner.post(f"/schools/{sid}/forms/definitions/{survey_id}/remind")).json()
        assert rem["parents_reminded"] == 1

        # Publication notice deduplication
        async with world.db() as db:
            sf_row = await db.get(CustomFormDefinition, uuid.UUID(survey_id))
            assert sf_row is not None
            first_n = await send_form_publication_notice(db, sid, sf_row)
            await db.commit()
            second_n = await send_form_publication_notice(db, sid, sf_row)
            assert first_n >= 1
            assert second_n == 0

    # 2. Staff Portal: eligible teacher (without forms.read) submits; ineligible staff denied
    async with world.client() as t_ok, world.client() as t_no:
        assert (await t_ok.post("/sessions", json={"identifier": staff_ok_email, "password": pw})).status_code == 200
        assert (await t_ok.post("/sessions/context", json={"school_id": str(sid), "context_type": "staff"})).status_code == 200
        ok_forms = (await t_ok.get(f"/schools/{sid}/forms/my-forms")).json()
        assert any(f["id"] == staff_form_id for f in ok_forms)
        assert (await t_ok.post(f"/schools/{sid}/forms/definitions/{staff_form_id}/submit", json={"answers": {"rating": 5}})).status_code == 200
        # Cannot view other responses
        assert (await t_ok.get(f"/schools/{sid}/forms/submissions?form_id={staff_form_id}")).status_code == 403

        assert (await t_no.post("/sessions", json={"identifier": staff_no_email, "password": pw})).status_code == 200
        assert (await t_no.post("/sessions/context", json={"school_id": str(sid), "context_type": "staff"})).status_code == 200
        no_forms = (await t_no.get(f"/schools/{sid}/forms/my-forms")).json()
        assert all(f["id"] != staff_form_id for f in no_forms)
        assert (await t_no.post(f"/schools/{sid}/forms/definitions/{staff_form_id}/submit", json={"answers": {"rating": 1}})).status_code == 403

    # 3. Form attachment upload security & revocation hiding my-forms (even WITHOUT student_id!)
    import base64

    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    # Create a dedicated form WITH a file field so attachment rules are tested properly
    async with world.db() as db:
        owner_u = await db.scalar(select(User).join(Membership, Membership.user_id == User.id).where(Membership.school_id == sid, Membership.context_type == "staff").limit(1))
        assert owner_u is not None
        att_form = CustomFormDefinition(
            school_id=sid,
            form_key=f"att_form_{tag}",
            title="Document Upload Form",
            status="published",
            audience_type="parents",
            audience_config={},
            response_policy="one_per_student",
            is_active=True,
            version=1,
            created_by_user_id=owner_u.id,
            published_at=now,
            fields_json=[{"key": "doc", "label": "Supporting document", "field_type": "file", "required": True}],
        )
        db.add(att_form)
        await db.commit()
        att_form_id = str(att_form.id)

    async with world.client() as father:
        assert (await father.post("/sessions", json={"identifier": g1_email, "password": pw})).status_code == 200
        assert (await father.post("/sessions/context", json={"school_id": str(sid), "context_type": "guardian"})).status_code == 200

        # Upload to form WITH NO file field -> 422
        assert (
            await father.post(
                f"/schools/{sid}/forms/definitions/{survey_id}/attachments",
                json={
                    "filename": "proof.png",
                    "content_type": "image/png",
                    "content_base64": base64.b64encode(png_bytes).decode("ascii"),
                    "student_id": c1_id,
                },
            )
        ).status_code == 422

        # Upload to form WITH file field -> 201
        att_ok = await father.post(
            f"/schools/{sid}/forms/definitions/{att_form_id}/attachments",
            json={
                "filename": "proof.png",
                "content_type": "image/png",
                "content_base64": base64.b64encode(png_bytes).decode("ascii"),
                "student_id": c1_id,
            },
        )
        assert att_ok.status_code == 201
        att_ref = att_ok.json()["reference"]
        assert att_ref.startswith("stored-file:")
        uploaded_fid = att_ok.json()["file_id"]

        # Reusing Child A's attachment for Child B -> 403!
        assert (
            await father.post(
                f"/schools/{sid}/forms/definitions/{att_form_id}/submit",
                json={"subject_id": c2_id, "answers": {"doc": att_ref}},
            )
        ).status_code == 403

        # Forged attachment reference on submit -> 422 (tested before valid submission)
        assert (
            await father.post(
                f"/schools/{sid}/forms/definitions/{att_form_id}/submit",
                json={"subject_id": c1_id, "answers": {"doc": f"stored-file:{uuid.uuid4()}:fake.png"}},
            )
        ).status_code == 422

        # Valid submission for Child A with its own attachment -> 200
        assert (
            await father.post(
                f"/schools/{sid}/forms/definitions/{att_form_id}/submit",
                json={"subject_id": c1_id, "answers": {"doc": att_ref}},
            )
        ).status_code == 200

        # Before revocation: father CAN download Child A's attachment (200)
        assert (await father.get(f"/schools/{sid}/files/{uploaded_fid}")).status_code == 200

        # Disguised executable -> 422
        att_bad = await father.post(
            f"/schools/{sid}/forms/definitions/{att_form_id}/attachments",
            json={
                "filename": "bad.png",
                "content_type": "image/png",
                "content_base64": base64.b64encode(b"MZ\x90\x00fake").decode("ascii"),
                "student_id": c1_id,
            },
        )
        assert att_bad.status_code == 422

        # Before revocation: father sees Ahmed's submission in my-submissions AND my-forms (without student_id)
        mine_before = (await father.get(f"/schools/{sid}/forms/my-submissions")).json()
        assert any(s["subject_id"] == c1_id for s in mine_before)
        mf_before = next(f for f in (await father.get(f"/schools/{sid}/forms/my-forms")).json() if f["id"] == survey_id)
        assert mf_before["my_submission"] is not None

        # Revoke father's link to Ahmed (Fatima stays verified!)
        async with world.db() as db:
            lnk = await db.scalar(
                select(StudentGuardianLink).where(
                    StudentGuardianLink.school_id == sid,
                    StudentGuardianLink.student_id == uuid.UUID(c1_id),
                    StudentGuardianLink.guardian_id == (
                        await db.scalar(select(Guardian.id).where(Guardian.school_id == sid, Guardian.user_id == (
                            await db.scalar(select(User.id).where(User.email == g1_email))
                        )))
                    ),
                )
            )
            assert lnk is not None
            lnk.revoked_at = datetime.now(timezone.utc)
            await db.commit()

        # IMMEDIATELY hidden from my-submissions AND from my-forms (even WITHOUT student_id!)
        mine_after = (await father.get(f"/schools/{sid}/forms/my-submissions")).json()
        assert all(s["subject_id"] != c1_id for s in mine_after)
        assert (await father.get(f"/schools/{sid}/forms/my-submissions?student_id={c1_id}")).status_code == 403
        mf_after = next(f for f in (await father.get(f"/schools/{sid}/forms/my-forms")).json() if f["id"] == survey_id)
        assert mf_after["my_submission"] is None
        # Downloading Child A's attachment after revocation -> 403!
        assert (await father.get(f"/schools/{sid}/files/{uploaded_fid}")).status_code == 403

    # Staff with only files.read CANNOT download a confidential form attachment (403)
    fr_email = f"files-only-{tag}@example.test"
    async with world.db() as db:
        fr_role = Role(school_id=sid, code=f"files_only_{tag}", name="Files Read Only", is_system=False)
        db.add(fr_role)
        await db.flush()
        db.add(RolePermission(school_id=sid, role_id=fr_role.id, permission_key="files.read"))
        fr_u = User(email=fr_email, full_name="Files Only Staff", password_hash=pw_hash, account_state="active", email_verified_at=now)
        db.add(fr_u)
        await db.flush()
        fr_m = Membership(school_id=sid, user_id=fr_u.id, context_type="staff", status="active")
        db.add(fr_m)
        await db.flush()
        db.add(RoleGrant(school_id=sid, membership_id=fr_m.id, role_id=fr_role.id, campus_id=None))
        await db.commit()
    async with world.client() as fr_client:
        assert (await fr_client.post("/sessions", json={"identifier": fr_email, "password": pw})).status_code == 200
        assert (await fr_client.post("/sessions/context", json={"school_id": str(sid), "context_type": "staff"})).status_code == 200
        assert (await fr_client.get(f"/schools/{sid}/files/{uploaded_fid}")).status_code == 403
