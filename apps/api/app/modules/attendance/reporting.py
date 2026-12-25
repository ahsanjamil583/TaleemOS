import calendar
import csv
import io
import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.attendance.models import AttendanceMark, AttendanceRegister
from app.modules.imports.parser import sanitize_csv_cell
from app.modules.setup.models import ClassLevel, SchoolCalendar, SchoolSetting, Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import School


@dataclass(frozen=True)
class MonthlyPupilStats:
    student_id: uuid.UUID
    enrolment_id: uuid.UUID
    admission_no: str
    full_name: str
    roll_no: str
    present: int
    absent: int
    late: int
    leave: int
    half_day: int
    sessions_marked: int
    attendance_percentage: float | None
    display_rate: str
    repeated_absence: bool


@dataclass(frozen=True)
class MonthlyRegisterReport:
    school_name: str
    document_header: str | None
    section_id: uuid.UUID
    section_name: str
    month: str
    expected_school_days: int
    confirmed_sessions: int
    missing_register_days: int
    no_sessions: bool
    totals: dict[str, int]
    pupils: list[MonthlyPupilStats]


def _count_expected_school_days(
    year: int,
    month_num: int,
    working_days: list[str] | None,
    holidays: list[dict] | None,
) -> int:
    allowed_weekdays = set(working_days or ["mon", "tue", "wed", "thu", "fri"])
    holiday_dates = {
        str(h.get("date")) for h in (holidays or []) if isinstance(h, dict) and h.get("date")
    }
    _, num_days = calendar.monthrange(year, month_num)
    count = 0
    for day in range(1, num_days + 1):
        d = date(year, month_num, day)
        weekday_code = d.strftime("%a").lower()[:3]
        if weekday_code in allowed_weekdays and d.isoformat() not in holiday_dates:
            count += 1
    return count


async def build_monthly_register_report(
    session: AsyncSession,
    school_id: uuid.UUID,
    section_id: uuid.UUID,
    month_str: str,
    *,
    min_absences: int = 3,
) -> MonthlyRegisterReport | None:
    year_s, month_s = month_str.split("-")
    year = int(year_s)
    month_num = int(month_s)
    _, last_day = calendar.monthrange(year, month_num)
    month_start = date(year, month_num, 1)
    month_end = date(year, month_num, last_day)

    school = await session.scalar(select(School).where(School.id == school_id))
    assert school is not None

    branding_setting = await session.scalar(
        select(SchoolSetting).where(
            SchoolSetting.school_id == school_id,
            SchoolSetting.key == "branding_policy",
        )
    )
    document_header = (
        str(branding_setting.value.get("document_header"))
        if branding_setting and branding_setting.value.get("document_header")
        else None
    )

    sec_row = (
        await session.execute(
            select(Section, ClassLevel)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .where(
                Section.school_id == school_id,
                Section.id == section_id,
                ClassLevel.school_id == school_id,
            )
        )
    ).first()
    if sec_row is None:
        return None
    sec, cls = sec_row
    section_name = f"{cls.name} - {sec.name}"

    cal = await session.scalar(
        select(SchoolCalendar).where(SchoolCalendar.school_id == school_id)
    )
    expected_days = _count_expected_school_days(
        year,
        month_num,
        cal.working_days if cal else None,
        cal.holidays if cal else None,
    )

    registers = (
        await session.scalars(
            select(AttendanceRegister).where(
                AttendanceRegister.school_id == school_id,
                AttendanceRegister.section_id == section_id,
                AttendanceRegister.slot_key == "DAY",
                AttendanceRegister.register_date >= month_start,
                AttendanceRegister.register_date <= month_end,
                AttendanceRegister.state.in_(("confirmed", "corrected")),
            )
        )
    ).all()
    register_ids = [r.id for r in registers]
    confirmed_sessions = len(registers)
    missing_days = max(0, expected_days - confirmed_sessions)

    enrolments = (
        await session.execute(
            select(Enrolment, Student)
            .join(Student, Student.id == Enrolment.student_id)
            .where(
                Enrolment.school_id == school_id,
                Enrolment.section_id == section_id,
                Enrolment.starts_on <= month_end,
                Student.school_id == school_id,
            )
            .where((Enrolment.ends_on.is_(None)) | (Enrolment.ends_on >= month_start))
            .order_by(Enrolment.roll_no.asc(), Student.full_name.asc())
        )
    ).all()

    marks_by_enr: dict[uuid.UUID, dict[str, int]] = {}
    totals: dict[str, int] = {"P": 0, "A": 0, "L": 0, "LV": 0, "H": 0}

    if register_ids:
        marks = (
            await session.scalars(
                select(AttendanceMark).where(
                    AttendanceMark.school_id == school_id,
                    AttendanceMark.register_id.in_(register_ids),
                )
            )
        ).all()
        for m in marks:
            bucket = marks_by_enr.setdefault(
                m.enrolment_id, {"P": 0, "A": 0, "L": 0, "LV": 0, "H": 0}
            )
            bucket[m.status] = bucket.get(m.status, 0) + 1
            totals[m.status] = totals.get(m.status, 0) + 1

    pupils: list[MonthlyPupilStats] = []
    for enr, stu in enrolments:
        counts = marks_by_enr.get(enr.id, {"P": 0, "A": 0, "L": 0, "LV": 0, "H": 0})
        marked = sum(counts.values())
        if confirmed_sessions == 0 or marked == 0:
            pct: float | None = None
            display_rate = "No sessions"
        else:
            equiv = counts["P"] + counts["L"] + (0.5 * counts["H"])
            pct = round((equiv / marked) * 100.0, 1)
            display_rate = f"{pct:.1f}%"

        pupils.append(
            MonthlyPupilStats(
                student_id=stu.id,
                enrolment_id=enr.id,
                admission_no=stu.admission_no,
                full_name=stu.full_name,
                roll_no=enr.roll_no,
                present=counts["P"],
                absent=counts["A"],
                late=counts["L"],
                leave=counts["LV"],
                half_day=counts["H"],
                sessions_marked=marked,
                attendance_percentage=pct,
                display_rate=display_rate,
                repeated_absence=counts["A"] >= min_absences,
            )
        )

    return MonthlyRegisterReport(
        school_name=school.name,
        document_header=document_header,
        section_id=section_id,
        section_name=section_name,
        month=month_str,
        expected_school_days=expected_days,
        confirmed_sessions=confirmed_sessions,
        missing_register_days=missing_days,
        no_sessions=confirmed_sessions == 0,
        totals=totals,
        pupils=pupils,
    )


def render_monthly_csv(report: MonthlyRegisterReport) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "roll_no",
            "admission_no",
            "student_name",
            "P",
            "A",
            "L",
            "LV",
            "H",
            "sessions_marked",
            "attendance_rate",
            "repeated_absence",
        ]
    )
    for p in report.pupils:
        writer.writerow(
            [
                sanitize_csv_cell(p.roll_no),
                sanitize_csv_cell(p.admission_no),
                sanitize_csv_cell(p.full_name),
                str(p.present),
                str(p.absent),
                str(p.late),
                str(p.leave),
                str(p.half_day),
                str(p.sessions_marked),
                p.display_rate,
                "YES" if p.repeated_absence else "NO",
            ]
        )
    writer.writerow(
        [
            "TOTALS",
            report.month,
            sanitize_csv_cell(report.section_name),
            str(report.totals["P"]),
            str(report.totals["A"]),
            str(report.totals["L"]),
            str(report.totals["LV"]),
            str(report.totals["H"]),
            f"confirmed={report.confirmed_sessions}/expected={report.expected_school_days}",
            "No sessions" if report.no_sessions else "OK",
            "",
        ]
    )
    return output.getvalue()


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_monthly_pdf(report: MonthlyRegisterReport) -> bytes:
    """Generate a minimal, standards-compliant PDF 1.4 printable attendance register."""
    lines = [
        f"{report.school_name} - Monthly Attendance Register",
        f"Section: {report.section_name} | Month: {report.month}",
        f"Expected School Days: {report.expected_school_days} | Confirmed Sessions: {report.confirmed_sessions} | Missing: {report.missing_register_days}",
    ]
    if report.document_header:
        lines.insert(1, report.document_header)
    lines.append("-" * 78)
    lines.append("Roll  AdmNo   Name                      P    A    L   LV    H  Rate")
    lines.append("-" * 78)
    for p in report.pupils:
        name_col = p.full_name[:22].ljust(22)
        lines.append(
            f"{p.roll_no[:4].ljust(4)}  {p.admission_no[:6].ljust(6)}  {name_col}  "
            f"{str(p.present).rjust(3)}  {str(p.absent).rjust(3)}  {str(p.late).rjust(3)}  "
            f"{str(p.leave).rjust(3)}  {str(p.half_day).rjust(3)}  {p.display_rate}"
        )
    lines.append("-" * 78)
    t = report.totals
    lines.append(
        f"TOTALS ({len(report.pupils)} pupils)             "
        f"{str(t['P']).rjust(3)}  {str(t['A']).rjust(3)}  {str(t['L']).rjust(3)}  "
        f"{str(t['LV']).rjust(3)}  {str(t['H']).rjust(3)}"
    )

    content_ops = ["BT", "/F1 9 Tf", "40 760 Td", "12 TL"]
    for idx, line in enumerate(lines):
        escaped = _pdf_escape(line)
        if idx == 0:
            content_ops.append(f"({escaped}) Tj")
        else:
            content_ops.append(f"T* ({escaped}) Tj")
    content_ops.append("ET")
    stream_bytes = "\n".join(content_ops).encode("latin-1", errors="replace")

    objects: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj)

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return buf.getvalue()
