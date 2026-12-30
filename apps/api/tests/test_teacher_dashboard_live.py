from datetime import date, timedelta
import uuid

from sqlalchemy import select

from app.modules.tenancy.models import Membership, Role, RoleGrant, User
from tests.test_homework_imports_live import assign, enrol
from tests.test_hybrid_flows_live import PASSWORD, pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school, school  # noqa: F401

TODAY = date.today()


async def test_teacher_dashboard_isolation_and_permissions(world, school) -> None:  # noqa: F811
    base = f"/schools/{school.sid}"

    # 1. Existing teacher t1 (has staff profile, no assignments yet)
    async with world.client() as t1:
        await school.sign_in(t1, "t1")

        # Teacher must NOT access reception, owner, or accounts dashboards
        assert (await t1.get(f"{base}/dashboards/reception")).status_code == 403
        assert (await t1.get(f"{base}/dashboards/owner")).status_code == 403
        assert (await t1.get(f"{base}/dashboards/accounts")).status_code == 403

        # Teacher CAN access /dashboards/teacher with clean empty state
        td = await t1.get(f"{base}/dashboards/teacher")
        assert td.status_code == 200, td.text
        body = td.json()
        assert body["header"]["teacher_name"] == "Teacher t1"
        assert body["header"]["has_staff_profile"] is True
        assert body["overview"]["assigned_classes_count"] == 0
        assert body["overview"]["assigned_students_count"] == 0

    # 2. Assign t1 to section "a" + enrol 2 pupils -> verify deduplicated counts
    await assign(world, school, "a")
    await enrol(world, school, "a", TODAY)
    await enrol(world, school, "a", TODAY)

    async with world.client() as t1:
        await school.sign_in(t1, "t1")
        td2 = await t1.get(f"{base}/dashboards/teacher")
        assert td2.status_code == 200, td2.text
        data2 = td2.json()
        assert data2["overview"]["assigned_classes_count"] == 1
        assert data2["overview"]["assigned_students_count"] == 2
        assert data2["overview"]["classes_awaiting_attendance"] == 1

    # 3. Receptionist still has access to /dashboards/reception and NOT /dashboards/teacher
    rec_email = f"rec-{uuid.uuid4().hex[:6]}@example.test"
    sid = uuid.UUID(school.sid)
    async with world.db() as db:
        rec_role_id = await db.scalar(
            select(Role.id).where(Role.school_id == sid, Role.code == "receptionist")
        )
        password_hash = await db.scalar(
            select(User.password_hash).where(User.email == f"owner-{school.slug}@example.test")
        )
        rec_user = User(
            email=rec_email,
            full_name="Reception User",
            account_state="active",
            password_hash=password_hash,
        )
        db.add(rec_user)
        await db.flush()
        rec_member = Membership(
            school_id=sid, user_id=rec_user.id, context_type="staff", status="active"
        )
        db.add(rec_member)
        await db.flush()
        db.add(RoleGrant(school_id=sid, membership_id=rec_member.id, role_id=rec_role_id))
        await db.commit()

    async with world.client() as rec:
        login = await rec.post(
            "/sessions",
            json={"identifier": rec_email, "password": PASSWORD},
        )
        assert login.status_code in (200, 201), login.text
        sw = await rec.post(
            "/sessions/context",
            json={"school_id": school.sid, "context_type": "staff"},
        )
        assert sw.status_code == 200, sw.text
        assert (await rec.get(f"{base}/dashboards/reception")).status_code == 200
        assert (await rec.get(f"{base}/dashboards/teacher")).status_code == 403

    # 4. Cross-school isolation: teacher cannot read another school's dashboard
    async with world.operator() as op:
        other = await make_school(world, op, starts=TODAY, ends=TODAY + timedelta(days=300))
    async with world.client() as t1:
        await school.sign_in(t1, "t1")
        assert (
            await t1.get(f"/schools/{other.sid}/dashboards/teacher")
        ).status_code in (403, 404)
