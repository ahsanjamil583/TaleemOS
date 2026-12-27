"""Match the year and section text in a roster file to one school's own records.

Either the name or the code is accepted, ignoring case and extra spaces. When the
text fits more than one record the row is rejected; a record is never guessed.
"""

import csv
import io
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.imports.parser import sanitize_csv_cell
from app.modules.setup.models import ClassLevel, Section
from app.modules.tenancy.models import Campus, SchoolYear

MAX_LISTED = 10


def normalize_label(value: str) -> str:
    return " ".join(value.split()).casefold()


def _listed(descriptions: Iterable[str]) -> str:
    items = sorted(set(descriptions))
    text = ", ".join(items[:MAX_LISTED])
    extra = len(items) - MAX_LISTED
    return f"{text} and {extra} more" if extra > 0 else text


@dataclass(frozen=True)
class SectionOption:
    section: Section
    level: ClassLevel
    campus: Campus

    def labels(self) -> list[str]:
        """Accepted ways to write this section, shortest first."""
        short = [self.section.name, self.section.code]
        with_class = [f"{self.level.name}{sep}{s}" for sep in (" ", "-") for s in short]
        # Only the campus separates two campuses that both have a "Grade 7 A".
        with_campus = [
            f"{campus} {label}"
            for campus in (self.campus.name, self.campus.code)
            for label in with_class
        ]
        return [*short, *with_class, *with_campus]

    def describe(self) -> str:
        return (
            f'"{self.section.name}" (code {self.section.code}, '
            f"{self.level.name}, {self.campus.name})"
        )


def _describe_year(year: SchoolYear) -> str:
    return f'"{year.name}" (code {year.code})'


@dataclass
class RosterLookup:
    years: list[SchoolYear]
    sections: list[SectionOption]
    _years: dict[str, dict[uuid.UUID, SchoolYear]] = field(default_factory=dict)
    _sections: dict[str, dict[uuid.UUID, SectionOption]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for year in self.years:
            for label in (year.name, year.code):
                self._years.setdefault(normalize_label(label), {})[year.id] = year
        for option in self.sections:
            for label in option.labels():
                self._sections.setdefault(normalize_label(label), {})[option.section.id] = option

    def match_year(self, label: str) -> tuple[SchoolYear | None, str | None]:
        found = list(self._years.get(normalize_label(label), {}).values())
        if len(found) == 1:
            return found[0], None
        if found:
            return None, (
                f"Ambiguous school year: {label} matches {len(found)} school years: "
                f"{_listed(map(_describe_year, found))}. "
                "Use a name or code that belongs to only one of them"
            )
        if not self.years:
            return None, (
                f"Unknown school year: {label}. This school has no academic years yet; "
                "add one in School Setup first"
            )
        return None, (
            f"Unknown school year: {label}. "
            f"Available academic years: {_listed(map(_describe_year, self.years))}"
        )

    def match_section(
        self, label: str, year: SchoolYear | None
    ) -> tuple[Section | None, str | None]:
        """Find a section, looking only inside the row's academic year once it is known."""
        everywhere = list(self._sections.get(normalize_label(label), {}).values())
        if year is None:
            if not everywhere:
                return None, self._unknown_section(label, self.sections, "")
            # The year is already reported; several matches may only mean several years.
            return (everywhere[0].section if len(everywhere) == 1 else None), None

        found = [o for o in everywhere if o.section.school_year_id == year.id]
        if len(found) == 1:
            return found[0].section, None
        if found:
            return None, (
                f"Ambiguous section: {label} matches {len(found)} sections: "
                f"{_listed(o.describe() for o in found)}. "
                "Write the class before the section, or the campus, class and section, "
                f'for example "{found[0].campus.name} {found[0].level.name} '
                f'{found[0].section.code}"'
            )
        in_year = [o for o in self.sections if o.section.school_year_id == year.id]
        if everywhere:
            return None, self._unknown_section(
                label, in_year, f" (it belongs to another academic year, not {year.name})"
            )
        return None, self._unknown_section(label, in_year, "")

    @staticmethod
    def _unknown_section(label: str, options: list[SectionOption], note: str) -> str:
        if not options:
            return (
                f"Unknown section: {label}{note}. There are no sections for this academic year "
                "yet; add them in School Setup first"
            )
        return (
            f"Unknown section: {label}{note}. "
            f"Available sections: {_listed(o.describe() for o in options)}"
        )

    def choices(self) -> tuple[list[str], list[str]]:
        """Clear year and section labels to offer in a form."""
        years = [
            next((v for v in (y.name, y.code) if self.match_year(v)[0] is y), None)
            for y in self.years
        ]
        by_id = {y.id: y for y in self.years}
        sections = [
            next(
                (
                    v
                    for v in o.labels()
                    if self.match_section(v, by_id[o.section.school_year_id])[0] is o.section
                ),
                None,
            )
            for o in self.sections
        ]
        return sorted({y for y in years if y}), sorted({s for s in sections if s})

    def sample_year_and_sections(self, today: date) -> tuple[list[str], list[str]]:
        """Year and section text that is sure to be accepted: a name first, then a code."""

        def order(year: SchoolYear) -> tuple[int, int]:
            if year.starts_on <= today <= year.ends_on:
                return 0, 0
            if year.starts_on > today:
                return 1, (year.starts_on - today).days
            return 2, (today - year.ends_on).days

        for year in sorted(self.years, key=order):
            years = [v for v in (year.name, year.code) if self.match_year(v)[0] is year]
            options = [o for o in self.sections if o.section.school_year_id == year.id]
            options.sort(key=lambda o: (o.level.sort_order, o.section.name, o.section.code))
            for option in options:
                accepted = [
                    self.match_section(v, year)[0] is option.section for v in option.labels()
                ]
                # labels() alternates name, code, name, code…
                names = [v for v, ok in zip(option.labels()[::2], accepted[::2]) if ok]
                codes = [v for v, ok in zip(option.labels()[1::2], accepted[1::2]) if ok]
                if years and (names or codes):
                    return [years[0], years[-1]], [(names or codes)[0], (codes or names)[0]]
        return ["YOUR ACADEMIC YEAR"] * 2, ["YOUR SECTION"] * 2


async def load_roster_lookup(session: AsyncSession, school_id: uuid.UUID) -> RosterLookup:
    years = await session.scalars(select(SchoolYear).where(SchoolYear.school_id == school_id))
    sections = await session.execute(
        select(Section, ClassLevel, Campus)
        .join(ClassLevel, ClassLevel.id == Section.class_level_id)
        .join(Campus, Campus.id == Section.campus_id)
        .where(
            Section.school_id == school_id,
            ClassLevel.school_id == school_id,
            Campus.school_id == school_id,
        )
    )
    return RosterLookup(list(years.all()), [SectionOption(*row) for row in sections.all()])


def _to_csv(rows: list[list[str]]) -> str:
    output = io.StringIO()
    csv.writer(output).writerows([[sanitize_csv_cell(cell) for cell in row] for row in rows])
    # The byte-order mark lets Excel show Urdu text correctly; the importer accepts it.
    return "\ufeff" + output.getvalue()


def build_student_sample(headers: tuple[str, ...], lookup: RosterLookup, today: date) -> str:
    """Two made-up students using this school's real year and section."""
    years, sections = lookup.sample_year_and_sections(today)
    rows = []
    for i, (name, gender) in enumerate((("Sample Student One", "male"), ("Sample Student Two", "female"))):
        cells = {
            "admission_no": f"SAMPLE-00{i + 1}",
            "student_name": name,
            "year": years[i],
            "section": sections[i],
            "roll_no": f"SAMPLE-{i + 1}",
            "guardian_ref": f"SAMPLE-G{i + 1}",
            "phone": f"TEST_CONTACT_00{i + 1}",
            "gender": gender,
            "date_of_birth": f"2014-0{i + 5}-10",
        }
        rows.append([cells[h] for h in headers])
    return _to_csv([list(headers), *rows])


def build_staff_sample(headers: tuple[str, ...]) -> str:
    cells = {
        "employee_code": "SAMPLE-T1",
        "full_name": "Sample Teacher",
        "email": "sample.teacher@example.test",
        "phone": "TEST_CONTACT_001",
        "designation": "Teacher",
        "qualification": "B.Ed",
    }
    return _to_csv([list(headers), [cells[h] for h in headers]])
