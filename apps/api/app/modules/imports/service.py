import csv
import io
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.outbox import enqueue_outbox_event
from app.core.tenancy import TenantContext
from app.modules.imports.models import ImportBatch, ImportRow
from app.modules.imports.parser import mask_phone, normalize_phone, sanitize_csv_cell
from app.modules.setup.models import ClassLevel, Section
from app.modules.staff.models import StaffProfile
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Membership, SchoolYear, User

STUDENT_TARGET_FIELDS = (
    "admission_no",
    "student_name",
    "year",
    "section",
    "roll_no",
    "guardian_ref",
    "phone",
    "gender",
    "date_of_birth",
)

STAFF_TARGET_FIELDS = (
    "employee_code",
    "full_name",
    "email",
    "phone",
    "designation",
    "qualification",
)


def suggest_column_mapping(import_type: str, headers: list[str]) -> dict[str, str]:
    """Build initial target_field -> source_header mapping from matching column names."""
    target_fields = STUDENT_TARGET_FIELDS if import_type == "students" else STAFF_TARGET_FIELDS
    by_lower = {h.strip().lower(): h for h in headers}
    mapping: dict[str, str] = {}
    for field in target_fields:
        if field in by_lower:
            mapping[field] = by_lower[field]
    return mapping


def _extract_mapped(raw_data: dict[str, str], mapping: dict[str, str], field: str) -> str:
    source_col = mapping.get(field)
    if not source_col:
        return ""
    return (raw_data.get(source_col) or "").strip()


async def validate_and_map_batch(
    session: AsyncSession,
    school_id: uuid.UUID,
    batch: ImportBatch,
    rows: list[ImportRow],
    column_mapping: dict[str, str],
) -> None:
    """Apply column mapping, validate every row, and persist preview counts."""
    batch.column_mapping = dict(column_mapping)

    if batch.import_type == "students":
        await _validate_student_rows(session, school_id, rows, column_mapping)
    else:
        await _validate_staff_rows(session, school_id, rows, column_mapping)

    valid_count = sum(1 for r in rows if r.is_valid)
    error_count = len(rows) - valid_count
    batch.valid_rows = valid_count
    batch.error_rows = error_count
    batch.status = "mapped"
    await session.flush()


async def _validate_student_rows(
    session: AsyncSession,
    school_id: uuid.UUID,
    rows: list[ImportRow],
    mapping: dict[str, str],
) -> None:
    years = (
        await session.scalars(select(SchoolYear).where(SchoolYear.school_id == school_id))
    ).all()
    year_by_name = {y.name.strip().lower(): y for y in years}

    section_rows = (
        await session.execute(
            select(Section, ClassLevel)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .where(Section.school_id == school_id, ClassLevel.school_id == school_id)
        )
    ).all()
    section_lookup: dict[str, Section] = {}
    section_names_only: dict[str, list[Section]] = {}
    for sec, cls in section_rows:
        section_lookup[f"{cls.name.strip()}-{sec.name.strip()}".lower()] = sec
        section_lookup[f"{cls.name.strip()} {sec.name.strip()}".lower()] = sec
        section_names_only.setdefault(sec.name.strip().lower(), []).append(sec)

    existing_admissions = set(
        (
            await session.scalars(select(Student.admission_no).where(Student.school_id == school_id))
        ).all()
    )
    existing_rolls = set(
        (
            await session.execute(
                select(Enrolment.section_id, Enrolment.roll_no).where(
                    Enrolment.school_id == school_id
                )
            )
        ).all()
    )

    seen_admissions: set[str] = set()
    seen_section_rolls: set[tuple[uuid.UUID, str]] = set()

    for row in rows:
        errors: list[str] = []
        admission_no = _extract_mapped(row.raw_data, mapping, "admission_no")
        student_name = _extract_mapped(row.raw_data, mapping, "student_name")
        year_label = _extract_mapped(row.raw_data, mapping, "year")
        section_label = _extract_mapped(row.raw_data, mapping, "section")
        roll_no = _extract_mapped(row.raw_data, mapping, "roll_no")
        guardian_ref = _extract_mapped(row.raw_data, mapping, "guardian_ref") or None
        raw_phone = _extract_mapped(row.raw_data, mapping, "phone") or None
        gender = _extract_mapped(row.raw_data, mapping, "gender") or None
        dob_raw = _extract_mapped(row.raw_data, mapping, "date_of_birth") or None

        if not admission_no:
            errors.append("Missing required admission_no")
        if not student_name or len(student_name) < 2:
            errors.append("Missing or invalid student_name")
        if not year_label:
            errors.append("Missing required year")
        if not section_label:
            errors.append("Missing required section")
        if not roll_no:
            errors.append("Missing required roll_no")

        school_year = year_by_name.get(year_label.lower()) if year_label else None
        if year_label and school_year is None:
            errors.append(f"Unknown school year: {year_label}")

        section_obj: Section | None = None
        if section_label:
            key = section_label.lower()
            section_obj = section_lookup.get(key)
            if section_obj is None:
                candidates = section_names_only.get(key, [])
                if len(candidates) == 1:
                    section_obj = candidates[0]
            if section_obj is None:
                errors.append(f"Unknown section: {section_label}")

        normalized_phone, phone_err = normalize_phone(raw_phone)
        if phone_err:
            errors.append(phone_err)

        parsed_dob: str | None = None
        if dob_raw:
            try:
                parsed_dob = date.fromisoformat(dob_raw).isoformat()
            except ValueError:
                errors.append(f"Invalid date_of_birth (expected YYYY-MM-DD): {dob_raw}")

        if admission_no:
            adm_key = admission_no.lower()
            if adm_key in seen_admissions:
                errors.append(f"Duplicate admission_no in batch: {admission_no}")
            elif admission_no in existing_admissions:
                errors.append(f"Student admission_no already exists: {admission_no}")
            seen_admissions.add(adm_key)

        if section_obj is not None and roll_no:
            roll_key = (section_obj.id, roll_no)
            if roll_key in seen_section_rolls:
                errors.append(f"Duplicate roll_no {roll_no} in section {section_label} within batch")
            elif roll_key in existing_rolls:
                errors.append(f"Roll_no {roll_no} already assigned in section {section_label}")
            seen_section_rolls.add(roll_key)

        row.normalized_data = {
            "admission_no": admission_no or None,
            "student_name": student_name or None,
            "year": year_label or None,
            "school_year_id": str(school_year.id) if school_year else None,
            "starts_on": school_year.starts_on.isoformat() if school_year else None,
            "section": section_label or None,
            "section_id": str(section_obj.id) if section_obj else None,
            "roll_no": roll_no or None,
            "guardian_ref": guardian_ref,
            "phone": normalized_phone,
            "gender": gender,
            "date_of_birth": parsed_dob,
        }
        row.errors = errors
        row.is_valid = len(errors) == 0
        row.row_status = "valid" if row.is_valid else "error"
        row.error_summary = "; ".join(errors) if errors else None


async def _validate_staff_rows(
    session: AsyncSession,
    school_id: uuid.UUID,
    rows: list[ImportRow],
    mapping: dict[str, str],
) -> None:
    existing_codes = set(
        (
            await session.scalars(
                select(StaffProfile.employee_code).where(StaffProfile.school_id == school_id)
            )
        ).all()
    )
    seen_codes: set[str] = set()
    seen_emails: set[str] = set()

    for row in rows:
        errors: list[str] = []
        employee_code = _extract_mapped(row.raw_data, mapping, "employee_code")
        full_name = _extract_mapped(row.raw_data, mapping, "full_name")
        email = _extract_mapped(row.raw_data, mapping, "email").lower()
        raw_phone = _extract_mapped(row.raw_data, mapping, "phone") or None
        designation = _extract_mapped(row.raw_data, mapping, "designation") or "Teacher"
        qualification = _extract_mapped(row.raw_data, mapping, "qualification") or None

        if not employee_code:
            errors.append("Missing required employee_code")
        if not full_name or len(full_name) < 2:
            errors.append("Missing or invalid full_name")
        if not email or "@" not in email:
            errors.append("Missing or invalid email")

        normalized_phone, phone_err = normalize_phone(raw_phone)
        if phone_err:
            errors.append(phone_err)

        if employee_code:
            code_key = employee_code.lower()
            if code_key in seen_codes:
                errors.append(f"Duplicate employee_code in batch: {employee_code}")
            elif employee_code in existing_codes:
                errors.append(f"Staff employee_code already exists: {employee_code}")
            seen_codes.add(code_key)

        if email:
            if email in seen_emails:
                errors.append(f"Duplicate email in batch: {email}")
            seen_emails.add(email)

        row.normalized_data = {
            "employee_code": employee_code or None,
            "full_name": full_name or None,
            "email": email or None,
            "phone": normalized_phone,
            "designation": designation,
            "qualification": qualification,
        }
        row.errors = errors
        row.is_valid = len(errors) == 0
        row.row_status = "valid" if row.is_valid else "error"
        row.error_summary = "; ".join(errors) if errors else None


async def commit_approved_batch(
    session: AsyncSession,
    tenant: TenantContext,
    batch: ImportBatch,
    rows: list[ImportRow],
) -> tuple[int, int, bool]:
    """Commit valid rows of an approved batch idempotently."""
    if batch.status == "committed":
        return batch.committed_rows, batch.skipped_rows, True

    committed = 0
    skipped = 0

    for row in rows:
        if not row.is_valid or row.row_status != "valid":
            continue

        if batch.import_type == "students":
            adm_no = str(row.normalized_data["admission_no"])
            existing = await session.scalar(
                select(Student).where(
                    Student.school_id == tenant.school_id,
                    Student.admission_no == adm_no,
                )
            )
            if existing is not None:
                row.row_status = "skipped"
                row.target_record_id = existing.id
                skipped += 1
                continue

            dob_str = row.normalized_data.get("date_of_birth")
            student = Student(
                school_id=tenant.school_id,
                admission_no=adm_no,
                full_name=str(row.normalized_data["student_name"]),
                date_of_birth=date.fromisoformat(dob_str) if dob_str else None,
                gender=row.normalized_data.get("gender"),
                status="active",
                emergency_contact_phone=row.normalized_data.get("phone"),
            )
            session.add(student)
            await session.flush()

            enrolment = Enrolment(
                school_id=tenant.school_id,
                student_id=student.id,
                section_id=uuid.UUID(str(row.normalized_data["section_id"])),
                school_year_id=uuid.UUID(str(row.normalized_data["school_year_id"])),
                roll_no=str(row.normalized_data["roll_no"]),
                starts_on=date.fromisoformat(str(row.normalized_data["starts_on"])),
                status="active",
            )
            session.add(enrolment)
            await session.flush()

            row.row_status = "committed"
            row.target_record_id = student.id
            committed += 1
        else:
            emp_code = str(row.normalized_data["employee_code"])
            existing_staff = await session.scalar(
                select(StaffProfile).where(
                    StaffProfile.school_id == tenant.school_id,
                    StaffProfile.employee_code == emp_code,
                )
            )
            if existing_staff is not None:
                row.row_status = "skipped"
                row.target_record_id = existing_staff.id
                skipped += 1
                continue

            email = str(row.normalized_data["email"])
            user = await session.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(
                    email=email,
                    full_name=str(row.normalized_data["full_name"]),
                    phone=row.normalized_data.get("phone"),
                    status="active",
                )
                session.add(user)
                await session.flush()

            membership = await session.scalar(
                select(Membership).where(
                    Membership.school_id == tenant.school_id,
                    Membership.user_id == user.id,
                    Membership.context_type == "staff",
                )
            )
            if membership is None:
                membership = Membership(
                    school_id=tenant.school_id,
                    user_id=user.id,
                    context_type="staff",
                    status="active",
                )
                session.add(membership)
                await session.flush()

            profile = StaffProfile(
                school_id=tenant.school_id,
                membership_id=membership.id,
                employee_code=emp_code,
                full_name=str(row.normalized_data["full_name"]),
                designation=str(row.normalized_data.get("designation") or "Teacher"),
                qualification=row.normalized_data.get("qualification"),
                status="active",
            )
            session.add(profile)
            await session.flush()

            row.row_status = "committed"
            row.target_record_id = profile.id
            committed += 1

    batch.status = "committed"
    batch.committed_rows = committed
    batch.skipped_rows = skipped
    batch.committed_at = datetime.now(timezone.utc)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="import.committed",
        target_type="import_batch",
        target_id=str(batch.id),
        metadata={
            "import_type": batch.import_type,
            "committed_rows": committed,
            "skipped_rows": skipped,
        },
    )
    await enqueue_outbox_event(
        session,
        school_id=tenant.school_id,
        event_type="import.committed",
        aggregate_type="import_batch",
        aggregate_id=str(batch.id),
        payload={
            "import_type": batch.import_type,
            "committed_rows": committed,
            "skipped_rows": skipped,
        },
    )
    return committed, skipped, False


def build_safe_normalized_preview(normalized_data: dict[str, str | None]) -> tuple[dict[str, str | None], str | None]:
    """Return a copy of normalized_data with phone masked for safe review lists."""
    safe = dict(normalized_data)
    masked = mask_phone(safe.get("phone"))
    if "phone" in safe and safe["phone"] is not None:
        safe["phone"] = masked
    return safe, masked


def build_error_csv(batch: ImportBatch, rows: list[ImportRow]) -> str:
    """Export rejected rows as CSV with formula-injection neutralization."""
    output = io.StringIO()
    writer = csv.writer(output)
    headers = ["row_number", "errors", *batch.headers]
    writer.writerow([sanitize_csv_cell(h) for h in headers])

    for row in rows:
        if row.is_valid:
            continue
        cells = [
            str(row.row_number),
            sanitize_csv_cell("; ".join(row.errors)),
            *[sanitize_csv_cell(row.raw_data.get(h, "")) for h in batch.headers],
        ]
        writer.writerow(cells)
    return output.getvalue()
