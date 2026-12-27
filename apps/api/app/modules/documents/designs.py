"""The printed designs: ID cards, certificates, letters, report cards, exam slips and fee challans."""

import io
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from reportlab.graphics.barcode import code128
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from app.modules.documents import kit as k

CARD = (153.07, 242.65)  # 54 x 85.6 mm, the size of a bank card
TITLES = {
    "id_card": "Identity Card",
    "admission_letter": "Admission Letter",
    "leaving_certificate": "School Leaving Certificate",
    "character_certificate": "Character Certificate",
    "achievement_award": "Certificate of Achievement",
    "staff_experience": "Experience Certificate",
    "report_card": "Report Card",
    "exam_slip": "Examination Roll Slip",
    "challan": "Fee Challan",
}
_TITLE_WORDS = re.compile(r"\b(card|report|certificate|letter|slip|award|challan)\b", re.IGNORECASE)


@dataclass
class Letterhead:
    school: str
    title: str
    number: str = ""
    issued: date = field(default_factory=date.today)
    signer: str = ""
    role: str = "Principal"
    logo: ImageReader | None = None
    contact: str = ""
    wording: str = ""
    sample: bool = False
    draft: bool = False


@dataclass
class Challan:
    """Money is in paisa. `arrears` is what is still open from earlier challans."""

    month: str
    due: date
    lines: list[tuple[str, int]]
    discount: int = 0
    arrears: int = 0
    paid: int = 0
    status: str = "issued"

    @property
    def payable(self) -> int:
        if self.status == "void":
            return 0
        return max(0, sum(amount for _, amount in self.lines) - self.discount - self.paid) + self.arrears


@dataclass
class Person:
    name: str
    ref: str
    staff: bool = False
    active: bool = True
    class_name: str = ""
    roll: str = ""
    father: str = ""
    guardian: str = ""
    gender: str = ""
    born: date | None = None
    joined: date | None = None
    left: date | None = None
    valid_until: date | None = None
    designation: str = ""
    qualification: str = ""


def split_header(header: str, doc_type: str) -> tuple[str, str]:
    """'City School - Identification Card' names the school and the document."""
    name = k.clean(header)
    parts = re.split(r"\s+[-–—|]\s+", name)
    if len(parts) > 1 and _TITLE_WORDS.search(parts[-1]):
        return " - ".join(parts[:-1]), parts[-1]
    return name, TITLES.get(doc_type, "Certificate")


def split_signature(signature: str) -> tuple[str, str]:
    """'Name (Principal)' becomes the name and the post; a post alone has no name."""
    found = re.fullmatch(r"(.*\S)\s*\((.*)\)", k.clean(signature))
    return (found[1], found[2]) if found else ("", k.clean(signature) or "Principal")


def day(value: date | None) -> str:
    return f"{value.day} {value:%B %Y}" if value else ""


def _short(value: date | None) -> str:
    return f"{value:%d %b %Y}" if value else ""


def _document(head: Letterhead, size: tuple[float, float], person: str, draw: Callable[[Canvas], None]) -> bytes:
    with k.RENDER_LOCK:
        k.load_fonts()
        out = io.BytesIO()
        c = Canvas(out, pagesize=size, pageCompression=1)
        c.setTitle(f"{head.title} - {person}")
        c.setAuthor(head.school)
        draw(c)
        c.save()
        return out.getvalue()


def _end_page(c: Canvas, head: Letterhead, size: tuple[float, float]) -> None:
    if head.sample or head.draft:
        k.sample_mark(c, *size, "DRAFT" if head.draft else "SAMPLE")
    c.showPage()


# --- ID card -------------------------------------------------------------------------------


def id_card(head: Letterhead, person: Person) -> bytes:
    w, h = CARD

    def band(c: Canvas, top: float, bottom: float, dip: float) -> None:
        for shift, colors in ((-3, (k.GOLD, k.GOLD_LIGHT)), (0, (k.FOREST, k.DEEP))):
            p = c.beginPath()
            p.moveTo(0, top)
            p.lineTo(w, top)
            p.lineTo(w, bottom + shift)
            p.curveTo(w * 0.7, bottom - dip + shift, w * 0.3, bottom - dip + shift, 0, bottom + shift)
            p.close()
            c.saveState()
            c.clipPath(p, stroke=0, fill=0)
            c.linearGradient(0, top, w, bottom - dip, colors)
            c.restoreState()

    def detail(c: Canvas, y: float, label: str, value: str) -> float:
        if not value:
            return y
        k.text(c, label, 14, y, k.SANS, 5.8, k.MUTED)
        k.text(c, value, 58, y, k.SANS_MEDIUM, 7, k.INK, fit=w - 72)
        c.setStrokeColor(k.LINE)
        c.setLineWidth(0.35)
        c.line(14, y - 4, w - 14, y - 4)
        return y - 12.8

    def draw(c: Canvas) -> None:
        # Front
        c.setFillColor(k.WHITE)
        c.rect(0, 0, w, h, stroke=0, fill=1)
        band(c, h, h - 84, 16)
        k.rosette(c, w - 6, h - 12, 58, k.WHITE, 0.10, 6)
        c.setFillColor(k.WHITE)
        c.circle(23, h - 24, 13.5, stroke=0, fill=1)
        k.crest(c, head.school, head.logo, 23, h - 24, 21)
        below = k.paragraph(
            c, [k.Span(head.school, k.SANS_BOLD, k.WHITE)], 42, h - 20, w - 50, 9, 1.18, max_height=22
        )
        k.text(c, head.title.upper(), 42, below + 1, k.SANS, 4.6, k.GOLD_LIGHT, fit=w - 50, spacing=0.5)

        px, py, pw, ph = w / 2 - 33, h - 131, 66, 80
        c.setFillColor(k.WHITE)
        c.setStrokeColor(k.GOLD)
        c.setLineWidth(1.4)
        c.roundRect(px, py, pw, ph, 5, stroke=1, fill=1)
        c.setFillColor(k.MIST)
        c.roundRect(px + 3, py + 3, pw - 6, ph - 6, 3, stroke=0, fill=1)
        c.saveState()
        clip = c.beginPath()
        clip.roundRect(px + 3, py + 3, pw - 6, ph - 6, 3)
        c.clipPath(clip, stroke=0, fill=0)
        c.setFillColor(k.HexColor("#CBD7CF"))
        c.circle(w / 2, py + 44, 11, stroke=0, fill=1)
        c.ellipse(w / 2 - 21, py - 16, w / 2 + 21, py + 29, stroke=0, fill=1)
        c.restoreState()
        k.text(c, "PHOTO", w / 2, py + 8, k.SANS_MEDIUM, 5, k.SAGE, "center", spacing=0.8)

        k.text(c, person.name, w / 2, py - 14, k.SANS_BOLD, 11, k.DEEP, "center", fit=w - 20)
        pill = person.designation if person.staff else person.class_name
        if pill:
            tw = min(w - 28, k.width(pill, k.SANS_MEDIUM, 6.4) + 16)
            c.setFillColor(k.HexColor("#E6EFE9"))
            c.roundRect(w / 2 - tw / 2, py - 30, tw, 11.5, 5.7, stroke=0, fill=1)
            k.text(c, pill, w / 2, py - 26.6, k.SANS_MEDIUM, 6.4, k.FOREST, "center", fit=tw - 10)
        y = py - 43
        if person.staff:
            y = detail(c, y, "Employee no.", person.ref)
            y = detail(c, y, "Joined", _short(person.joined))
        else:
            y = detail(c, y, "Admission no.", person.ref)
            y = detail(c, y, "Roll no.", person.roll)
            y = detail(c, y, "Father" if person.father else "Guardian", person.father or person.guardian)
        c.setFillColor(k.FOREST)
        c.rect(0, 0, w, 13, stroke=0, fill=1)
        c.setFillColor(k.GOLD)
        c.rect(0, 13, w, 1.4, stroke=0, fill=1)
        foot = f"Valid until {_short(person.valid_until)}" if person.valid_until else f"Issued {_short(head.issued)}"
        k.text(c, foot, w / 2, 4.6, k.SANS_MEDIUM, 5.6, k.WHITE, "center")
        _end_page(c, head, CARD)

        # Back
        c.setFillColor(k.WHITE)
        c.rect(0, 0, w, h, stroke=0, fill=1)
        k.rosette(c, w / 2, h / 2 + 8, 76, k.SAGE, 0.16)
        c.setFillColor(k.FOREST)
        c.rect(0, h - 26, w, 26, stroke=0, fill=1)
        c.setFillColor(k.GOLD)
        c.rect(0, h - 27.6, w, 1.6, stroke=0, fill=1)
        k.text(c, head.school, w / 2, h - 16.5, k.SANS_BOLD, 8, k.WHITE, "center", fit=w - 20)
        y = h - 43
        y = detail(c, y, "Card no.", head.number)
        y = detail(c, y, "Issued", _short(head.issued))
        for value in head.contact.split("•"):
            y = detail(c, y, "Email" if "@" in value else "Phone", value.strip())
        k.text(c, "Please note", 14, y - 5, k.SANS_BOLD, 6.4, k.FOREST)
        notes = head.wording or (
            "This card is the property of the school. Carry it every day and return it on leaving. "
            "If found, please hand it in at the school office."
        )
        k.paragraph(c, [k.Span(notes, k.SANS, k.MUTED)], 14, y - 15, w - 28, 5.8, 1.5, max_height=48)
        k.signature_small(c, w / 2, 64, 76, head.signer, head.role)
        if re.fullmatch(r"[ -~]{1,24}", person.ref):
            bar = code128.Code128(person.ref, barHeight=17, barWidth=0.62, quiet=False)
            if bar.width > w - 28:
                bar = code128.Code128(person.ref, barHeight=17, barWidth=0.62 * (w - 28) / bar.width, quiet=False)
            c.setFillColor(k.INK)
            bar.drawOn(c, w / 2 - bar.width / 2, 20)
            k.text(c, person.ref, w / 2, 12.5, k.SANS, 5.4, k.INK, "center", fit=w - 28)
        c.setFillColor(k.GOLD)
        c.rect(0, 5, w, 1.4, stroke=0, fill=1)
        c.setFillColor(k.FOREST)
        c.rect(0, 0, w, 5, stroke=0, fill=1)
        _end_page(c, head, CARD)

    return _document(head, CARD, person.name, draw)


# --- Certificates --------------------------------------------------------------------------


def _child_of(person: Person) -> str:
    if person.staff or not person.father:
        return ""
    word = {"male": "son", "m": "son", "female": "daughter", "f": "daughter"}.get(person.gender.lower(), "child")
    return f"{word} of"


def _fill(wording: str, person: Person) -> str:
    """Swap {name}, {class} and the others for the person's details; other braces stay as typed."""
    values = {
        "name": person.name,
        "father": person.father or person.guardian,
        "class": person.class_name,
        "roll_no": person.roll,
        "admission_no": person.ref,
        "designation": person.designation,
        "joined": day(person.joined),
        "left": day(person.left),
    }
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), wording)


def _certificate_body(doc_type: str, head: Letterhead, person: Person, remarks: str) -> list[k.Span]:
    s, b = k.Span, lambda value: k.Span(value, k.SERIF_BOLD)
    if head.wording:
        body = [s(_fill(head.wording, person))]
    elif doc_type == "achievement_award":
        return [s("in recognition of"), b(remarks or "outstanding effort, dedication and achievement")]
    elif doc_type == "staff_experience" or person.staff:
        body = [s("has served" if person.active else "served"), b(head.school), s("as"), b(person.designation or "a member of staff")]
        if person.joined:
            body += [s("since"), b(day(person.joined))]
        body.append(s(". We value this service and wish our colleague every success."))
    else:
        body = [s("is" if person.active else "was"), s("a student of"), b(head.school)]
        if person.class_name:
            body += [s("in"), b(person.class_name)]
        body.append(s(f"under admission number {person.ref}."))
        body.append(s("During this time the student has shown good conduct and moral character. We wish them every success."))
    if remarks:
        body += [k.Span("Remarks:", k.SERIF_ITALIC, k.GOLD_DARK), k.Span(remarks, k.SERIF_ITALIC)]
    return body


def certificate(doc_type: str, head: Letterhead, person: Person, remarks: str = "") -> bytes:
    size = landscape(A4)
    w, h = size
    award = doc_type == "achievement_award"

    def draw(c: Canvas) -> None:
        cx = w / 2
        k.frame(c, w, h)
        k.rosette(c, cx, h / 2 - 10, 200, k.SAGE, 0.2)
        k.crest(c, head.school, head.logo, cx, h - 90, 62)
        k.text(c, head.school, cx, h - 142, k.TITLE, 21, k.FOREST, "center", fit=w - 170)
        if head.contact:
            k.text(c, head.contact, cx, h - 156, k.SANS, 7.5, k.MUTED, "center", fit=w - 200)
        k.text(c, head.title, cx, h - 203, k.TITLE, 36, k.GOLD_DARK, "center", fit=w - 170)
        k.diamond_rule(c, cx, h - 220, 230)
        k.text(
            c, "This certificate is proudly presented to" if award else "This is to certify that",
            cx, h - 249, k.SERIF_ITALIC, 15, k.MUTED, "center",
        )  # fmt: skip
        k.text(c, person.name, cx, h - 293, k.SCRIPT if award else k.TITLE_LIGHT, 44 if award else 32, k.DEEP, "center", fit=w - 230)
        c.setStrokeColor(k.GOLD)
        c.setLineWidth(0.8)
        c.line(cx - 190, h - 305, cx + 190, h - 305)
        y = h - 328
        if _child_of(person):
            y = k.paragraph(
                c, [k.Span(_child_of(person), k.SERIF_ITALIC, k.MUTED), k.Span(person.father, k.SERIF_BOLD)],
                cx - 260, y, 520, 15, 1.5, "center",
            )  # fmt: skip
        k.paragraph(
            c, _certificate_body(doc_type, head, person, k.clean(remarks)),
            cx - 270, y, 540, 15.5, 1.5, "center", max_height=y - 158,
        )  # fmt: skip

        k.seal(c, cx, 118, 36, "EXCELLENCE" if award else "CERTIFIED")
        k.signature(c, w - 180, 96, 170, head.signer, head.role)
        k.text(c, day(head.issued), 180, 101, k.SERIF_BOLD, 13, k.INK, "center")
        c.setStrokeColor(k.INK)
        c.setLineWidth(0.7)
        c.line(95, 96, 265, 96)
        k.text(c, "Date of issue", 180, 82, k.SANS, 8, k.MUTED, "center")
        k.text(c, f"No. {head.number}", 180, 62, k.SANS, 6.8, k.MUTED, "center", fit=200)
        _end_page(c, head, size)

    return _document(head, size, person.name, draw)


def leaving_certificate(head: Letterhead, person: Person, remarks: str = "") -> bytes:
    w, h = A4
    rows = [
        ("Name of student", person.name),
        ("Father's name" if person.father or not person.guardian else "Guardian's name", person.father or person.guardian),
        ("Admission number", person.ref),
        ("Date of birth", day(person.born)),
        ("Date of joining", day(person.joined)),
        ("Class last attended", person.class_name),
        ("Roll number", person.roll),
        ("Date of leaving", day(person.left)),
        ("Remarks", k.clean(remarks)),
    ]

    def draw(c: Canvas) -> None:
        cx = w / 2
        k.frame(c, w, h)
        k.rosette(c, cx, h / 2 - 40, 210, k.SAGE, 0.18)
        k.crest(c, head.school, head.logo, cx, h - 98, 70)
        k.text(c, head.school, cx, h - 158, k.TITLE, 23, k.FOREST, "center", fit=w - 130)
        if head.contact:
            k.text(c, head.contact, cx, h - 173, k.SANS, 7.5, k.MUTED, "center", fit=w - 150)
        k.text(c, head.title, cx, h - 213, k.TITLE, 26, k.GOLD_DARK, "center", fit=w - 130)
        k.diamond_rule(c, cx, h - 229, 210)
        k.text(c, f"No. {head.number}", 70, h - 256, k.SANS, 8, k.MUTED, fit=250)
        k.text(c, day(head.issued), w - 70, h - 256, k.SANS, 8, k.MUTED, "right")
        intro = _fill(head.wording, person) or (
            "This is to certify that the student named below was enrolled at this school. "
            "The particulars are taken from the school record."
        )
        y = k.paragraph(c, [k.Span(intro)], 70, h - 282, w - 140, 13.5, 1.45, max_height=80) - 8
        for label, value in rows:
            tall = 44 if label == "Remarks" and value else 29
            c.setStrokeColor(k.LINE)
            c.setLineWidth(0.7)
            c.line(70, y - tall + 10, w - 70, y - tall + 10)
            k.text(c, label, 74, y - 8, k.SANS, 9, k.MUTED)
            if tall > 29:
                k.paragraph(c, [k.Span(value, k.SERIF_BOLD)], 230, y - 7, w - 304, 12.5, 1.25, max_height=32)
            else:
                k.text(c, value or "—", 230, y - 8, k.SERIF_BOLD, 13.5, k.INK if value else k.MUTED, fit=w - 304)
            y -= tall
        k.stamp_place(c, 140, 122, 38)
        k.signature(c, w - 160, 112, 170, head.signer, head.role)
        k.text(c, "This certificate is not valid if altered.", cx, 58, k.SERIF_ITALIC, 9.5, k.MUTED, "center")
        _end_page(c, head, A4)

    return _document(head, A4, person.name, draw)


# --- Letter, report card and slip ----------------------------------------------------------


def _page_header(c: Canvas, head: Letterhead, w: float, h: float) -> float:
    c.saveState()
    clip = c.beginPath()
    clip.rect(0, h - 96, w, 96)
    c.clipPath(clip, stroke=0, fill=0)
    c.linearGradient(0, h, w, h - 96, (k.FOREST, k.DEEP))
    k.rosette(c, w - 50, h - 30, 120, k.WHITE, 0.09, 7)
    c.restoreState()
    c.setFillColor(k.GOLD)
    c.rect(0, h - 99, w, 3, stroke=0, fill=1)
    c.setFillColor(k.WHITE)
    c.circle(78, h - 48, 32, stroke=0, fill=1)
    k.crest(c, head.school, head.logo, 78, h - 48, 48)
    k.text(c, head.school, 126, h - 48, k.TITLE, 22, k.WHITE, fit=w - 170)
    k.text(c, head.contact or head.title, 126, h - 66, k.SANS, 8.5, k.GOLD_LIGHT, fit=w - 170)
    return h - 99


def _page_footer(c: Canvas, head: Letterhead, w: float) -> None:
    c.setFillColor(k.FOREST)
    c.rect(0, 0, w, 10, stroke=0, fill=1)
    c.setFillColor(k.GOLD)
    c.rect(0, 10, w, 1.6, stroke=0, fill=1)
    if head.number:
        k.text(c, f"Document no. {head.number}", 46, 20, k.SANS, 7, k.MUTED, fit=w - 92)


def _facts(c: Canvas, facts: list[tuple[str, str]], x: float, top: float, w: float, columns: int = 3) -> float:
    """A soft panel of labelled facts. Empty ones are left out."""
    facts = [(label, value) for label, value in facts if value]
    rows = -(-len(facts) // columns)
    height = rows * 33 + 13
    c.setFillColor(k.MIST)
    c.roundRect(x, top - height, w, height, 8, stroke=0, fill=1)
    c.setFillColor(k.GOLD)
    c.rect(x, top - height + 8, 2.4, height - 16, stroke=0, fill=1)
    column = (w - 24) / columns
    for index, (label, value) in enumerate(facts):
        left, y = x + 16 + (index % columns) * column, top - 17 - (index // columns) * 33
        k.text(c, label, left, y, k.SANS, 7.4, k.MUTED)
        k.text(c, value, left, y - 13, k.SANS_MEDIUM, 10, k.INK, fit=column - 10)
    return top - height


def admission_letter(head: Letterhead, person: Person, remarks: str = "") -> bytes:
    w, h = A4

    def draw(c: Canvas) -> None:
        top = _page_header(c, head, w, h)
        k.rosette(c, w / 2, h / 2 - 40, 190, k.SAGE, 0.15)
        k.text(c, day(head.issued), w - 62, top - 38, k.SERIF, 12.5, k.INK, "right")
        k.text(c, head.title, 62, top - 76, k.TITLE, 25, k.FOREST, fit=w - 124)
        c.setFillColor(k.GOLD)
        c.rect(62, top - 88, 54, 2.4, stroke=0, fill=1)
        y = top - 122
        parent = person.father or person.guardian
        k.text(c, f"Dear {parent}," if parent else "Dear Parent or Guardian,", 62, y, k.SERIF, 13.5, k.INK, fit=w - 124)
        b = k.SERIF_BOLD
        body = [k.Span(_fill(head.wording, person))] if head.wording else [
            k.Span("We are pleased to confirm that"), k.Span(person.name, b), k.Span("has been admitted to"),
            k.Span(head.school, b), *([k.Span("in"), k.Span(person.class_name, b)] if person.class_name else []),
            k.Span(". We warmly welcome your family to our school."),
        ]  # fmt: skip
        y = k.paragraph(c, body, 62, y - 28, w - 124, 13.5, 1.55, max_height=190) - 8
        y = _facts(
            c,
            [("Student", person.name), ("Admission no.", person.ref), ("Class", person.class_name),
             ("Roll no.", person.roll), ("Date of joining", day(person.joined))],
            62, y, w - 124,
        ) - 30  # fmt: skip
        if k.clean(remarks):
            y = k.paragraph(c, [k.Span(remarks)], 62, y, w - 124, 13.5, 1.55, max_height=90) - 8
        k.paragraph(
            c, [k.Span("Please keep this letter for your records. We look forward to a happy and successful year together.")],
            62, y, w - 124, 13.5, 1.55,
        )  # fmt: skip
        k.text(c, "Yours sincerely,", 62, 178, k.SERIF, 13.5)
        k.signature(c, 147, 120, 170, head.signer, head.role)
        k.stamp_place(c, w - 116, 126, 38)
        _page_footer(c, head, w)
        _end_page(c, head, A4)

    return _document(head, A4, person.name, draw)


def _number(value: object) -> float | None:
    try:
        return float(str(value))
    except ValueError:
        return None


def _plain(value: object) -> str:
    number = _number(value)
    return f"{number:g}" if number is not None else k.clean(value).capitalize()


def _table_head(c: Canvas, y: float, left: float, right: float, columns: list[tuple[str, float, str]]) -> float:
    c.setFillColor(k.FOREST)
    c.roundRect(left, y - 22, right - left, 22, 5, stroke=0, fill=1)
    for label, x, align in columns:
        k.text(c, label, x, y - 14.5, k.SANS_MEDIUM, 8, k.WHITE, align)
    return y - 22


def report_card(
    head: Letterhead,
    person: Person,
    *,
    exam: str,
    percentage: str,
    grade: str,
    components: list[dict],
    attendance: dict,
    comment: str = "",
) -> bytes:
    w, h = A4
    left, right = 46, w - 46
    columns = [("Subject", left + 12, "left"), ("Total", 318, "right"), ("Obtained", 378, "right"), ("Weight", 428, "right"), ("Result", 446, "left")]  # fmt: skip

    def draw(c: Canvas) -> None:
        y = _page_header(c, head, w, h) - 32
        k.text(c, head.title, left, y, k.TITLE, 20, k.FOREST, fit=330)
        k.text(c, exam, right, y + 1, k.SANS_MEDIUM, 10.5, k.GOLD_DARK, "right", fit=165)
        y = _facts(
            c,
            [("Student", person.name), ("Admission no.", person.ref), ("Class", person.class_name),
             ("Roll no.", person.roll), ("Father" if person.father else "Guardian", person.father or person.guardian),
             ("Date", day(head.issued))],
            left, y - 16, right - left,
        ) - 16  # fmt: skip

        # Overall result and attendance, side by side
        half = (right - left - 14) / 2
        c.setFillColor(k.FOREST)
        c.roundRect(left, y - 74, half, 74, 8, stroke=0, fill=1)
        k.text(c, "Overall result", left + 18, y - 21, k.SANS, 8.5, k.GOLD_LIGHT)
        k.text(c, f"{percentage}%", left + 18, y - 55, k.SANS_BOLD, 29, k.WHITE, fit=half * 0.55)
        c.setFillColor(k.GOLD)
        c.circle(left + half - 42, y - 37, 25, stroke=0, fill=1)
        c.setStrokeColor(k.IVORY)
        c.setLineWidth(1)
        c.circle(left + half - 42, y - 37, 21.5, stroke=1, fill=0)
        k.text(c, grade, left + half - 42, y - 41, k.TITLE, 19, k.DEEP, "center", fit=36)
        k.text(c, "GRADE", left + half - 42, y - 52, k.SANS_MEDIUM, 5, k.DEEP, "center")
        x = left + half + 14
        c.setStrokeColor(k.LINE)
        c.setLineWidth(1)
        c.roundRect(x, y - 74, half, 74, 8, stroke=1, fill=0)
        k.text(c, "Attendance", x + 16, y - 21, k.SANS, 8.5, k.MUTED)
        marks = [("Present", "P"), ("Late", "L"), ("Half day", "H"), ("Leave", "LV"), ("Absent", "A")]
        for index, (label, code) in enumerate(marks):
            spot = x + half * (index + 0.5) / 5
            k.text(c, str(attendance.get(code, 0)), spot, y - 46, k.SANS_BOLD, 14, k.INK, "center")
            k.text(c, label, spot, y - 60, k.SANS, 7, k.MUTED, "center")
        y = _table_head(c, y - 90, left, right, columns)

        for index, row in enumerate(components):
            if y - 25 < 60:
                _page_footer(c, head, w)
                _end_page(c, head, A4)
                y = _table_head(c, _page_header(c, head, w, h) - 24, left, right, columns)
            if index % 2:
                c.setFillColor(k.MIST)
                c.rect(left, y - 25, right - left, 25, stroke=0, fill=1)
            base = y - 16
            k.text(c, row.get("title"), left + 12, base, k.SANS_MEDIUM, 9.2, k.INK, fit=205)
            got, full = _number(row.get("obtained")), _number(row.get("max_marks"))
            k.text(c, _plain(row.get("max_marks")), 318, base, k.SANS, 9.2, k.MUTED, "right")
            k.text(c, "—" if got is None else _plain(got), 378, base, k.SANS_BOLD, 9.2, k.INK, "right")
            weight = _plain(row.get("weight_percent"))
            k.text(c, f"{weight}%" if weight else "", 428, base, k.SANS, 9.2, k.MUTED, "right")
            if got is not None and full:
                share = max(0.0, min(1.0, got / full))
                c.setFillColor(k.LINE)
                c.roundRect(446, base + 0.5, 58, 5, 2.5, stroke=0, fill=1)
                if share > 0:
                    c.setFillColor(k.SAGE)
                    c.roundRect(446, base + 0.5, max(5, 58 * share), 5, 2.5, stroke=0, fill=1)
                k.text(c, f"{share * 100:.0f}%", right - 8, base, k.SANS_MEDIUM, 8.4, k.INK, "right")
            else:
                k.text(c, _plain(row.get("obtained")), 446, base, k.SANS_MEDIUM, 8.4, k.MUTED, fit=95)
            y -= 25
        c.setStrokeColor(k.LINE)
        c.setLineWidth(0.8)
        c.line(left, y, right, y)

        if y < (236 if comment else 150):
            _page_footer(c, head, w)
            _end_page(c, head, A4)
            y = _page_header(c, head, w, h)
        if comment:
            y -= 18
            c.setFillColor(k.HexColor("#FBF6E9"))
            c.roundRect(left, y - 66, right - left, 66, 8, stroke=0, fill=1)
            k.text(c, "Teacher's comment", left + 16, y - 18, k.SANS_MEDIUM, 8.5, k.GOLD_DARK)
            k.paragraph(c, [k.Span(comment, k.SERIF_ITALIC)], left + 16, y - 34, right - left - 32, 12.5, 1.3, max_height=34)
        third = (right - left) / 3
        k.signature(c, left + third * 0.5, 86, third - 34, "", "Class teacher")
        k.signature(c, left + third * 1.5, 86, third - 34, "", "Parent or guardian")
        k.signature(c, left + third * 2.5, 86, third - 34, head.signer, head.role)
        _page_footer(c, head, w)
        _end_page(c, head, A4)

    return _document(head, A4, person.name, draw)


def exam_slip(head: Letterhead, person: Person, *, exam: str = "", papers: list[tuple[date, str, str, str]] = ()) -> bytes:
    """`papers` holds the date, title, kind and room of each paper."""
    w, h = A4
    left, right = 46, w - 46
    columns = [("Date", left + 12, "left"), ("Paper", 170, "left"), ("Type", 370, "left"), ("Room", 468, "left")]

    def draw(c: Canvas) -> None:
        y = _page_header(c, head, w, h) - 34
        k.text(c, head.title, left, y, k.TITLE, 20, k.FOREST, fit=330)
        k.text(c, exam, right, y + 1, k.SANS_MEDIUM, 10.5, k.GOLD_DARK, "right", fit=165)
        photo = 78
        bottom = _facts(
            c,
            [("Student", person.name), ("Roll no.", person.roll), ("Class", person.class_name),
             ("Admission no.", person.ref), ("Father" if person.father else "Guardian", person.father or person.guardian)],
            left, y - 18, right - left - photo - 14, columns=2,
        )  # fmt: skip
        c.setStrokeColor(k.GOLD)
        c.setLineWidth(1)
        c.roundRect(right - photo, y - 18 - 98, photo, 98, 6, stroke=1, fill=0)
        k.text(c, "PHOTO", right - photo / 2, y - 70, k.SANS_MEDIUM, 7, k.MUTED, "center", spacing=0.8)
        y = min(bottom, y - 116) - 20
        if papers:
            y = _table_head(c, y, left, right, columns)
        for index, (when, title, kind, room) in enumerate(papers):
            if y - 25 < 60:
                _page_footer(c, head, w)
                _end_page(c, head, A4)
                y = _table_head(c, _page_header(c, head, w, h) - 24, left, right, columns)
            if index % 2:
                c.setFillColor(k.MIST)
                c.rect(left, y - 25, right - left, 25, stroke=0, fill=1)
            k.text(c, f"{when:%a} {_short(when)}", left + 12, y - 16, k.SANS_MEDIUM, 9.2)
            k.text(c, title, 170, y - 16, k.SANS_MEDIUM, 9.2, fit=192)
            k.text(c, _plain(kind).replace("_", " "), 370, y - 16, k.SANS, 9.2, k.MUTED, fit=90)
            k.text(c, room or "To be announced", 468, y - 16, k.SANS, 9.2, k.INK, fit=right - 476)
            y -= 25
        if y < 250:
            _page_footer(c, head, w)
            _end_page(c, head, A4)
            y = _page_header(c, head, w, h)
        k.text(c, "Instructions", left, y - 30, k.SANS_BOLD, 10, k.FOREST)
        rules = [head.wording] if head.wording else [
            "Bring this slip to every paper.",
            "Reach the examination room before the paper starts.",
            "Mobile phones and notes are not allowed in the room.",
        ]  # fmt: skip
        y -= 48
        for rule in rules:
            c.setFillColor(k.GOLD)
            c.circle(left + 3, y + 3, 1.8, stroke=0, fill=1)
            y = k.paragraph(c, [k.Span(_fill(rule, person), k.SANS)], left + 14, y, right - left - 14, 9, 1.5, max_height=60) - 3
        k.stamp_place(c, left + 46, 92, 36)
        k.signature(c, right - 85, 86, 170, head.signer, head.role)
        _page_footer(c, head, w)
        _end_page(c, head, A4)

    return _document(head, A4, person.name, draw)


# --- Fee challan ---------------------------------------------------------------------------

_ONES = (
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
    "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen",
)  # fmt: skip
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety")


def _count_words(n: int) -> str:
    """Whole numbers as they are said in Pakistan: hundred, thousand, lakh, crore."""
    for size, name in ((10_000_000, "Crore"), (100_000, "Lakh"), (1000, "Thousand"), (100, "Hundred")):
        if n >= size:
            return f"{_count_words(n // size)} {name} {_count_words(n % size)}".strip()
    return _ONES[n] if n < 20 else f"{_TENS[n // 10]} {_ONES[n % 10]}".strip()


def amount_in_words(paisa: int) -> str:
    rupees, rest = divmod(paisa, 100)
    words = f"Rupees {_count_words(rupees) or 'Zero'}"
    return f"{words} and {_count_words(rest)} Paisa Only" if rest else f"{words} Only"


def _money(paisa: int) -> str:
    rupees, rest = divmod(paisa, 100)
    return f"{rupees:,}.{rest:02d}" if rest else f"{rupees:,}"


def _challan_copy(c: Canvas, head: Letterhead, person: Person, bill: Challan, copy: str, x: float, w: float) -> None:
    top, right = A4[0] - 18, x + w
    c.saveState()
    band = c.beginPath()
    band.roundRect(x, top - 50, w, 50, 6)
    c.clipPath(band, stroke=0, fill=0)
    c.linearGradient(x, top, right, top - 50, (k.FOREST, k.DEEP))
    k.rosette(c, right - 16, top - 12, 62, k.WHITE, 0.09, 7)
    c.setFillColor(k.GOLD)
    c.rect(x, top - 50, w, 2.2, stroke=0, fill=1)
    c.restoreState()
    c.setFillColor(k.WHITE)
    c.circle(x + 26, top - 24, 17.5, stroke=0, fill=1)
    k.crest(c, head.school, head.logo, x + 26, top - 24, 26)
    k.text(c, head.school, x + 51, top - 23 if head.contact else top - 29, k.TITLE, 14, k.WHITE, fit=w - 60)
    k.text(c, head.contact, x + 51, top - 35, k.SANS, 6.2, k.GOLD_LIGHT, fit=w - 60)

    y = top - 69
    k.text(c, head.title, x, y, k.TITLE, 13.5, k.FOREST, fit=w - 104)
    c.setFillColor(k.GOLD)
    c.rect(x, y - 6, 30, 1.6, stroke=0, fill=1)
    pill = k.width(copy, k.SANS_MEDIUM, 6.6) + 16
    c.setFillColor(k.MIST)
    c.setStrokeColor(k.SAGE)
    c.setLineWidth(0.6)
    c.roundRect(right - pill, y - 4, pill, 14, 7, stroke=1, fill=1)
    k.text(c, copy, right - 8, y + 0.6, k.SANS_MEDIUM, 6.6, k.FOREST, "right")

    # The month and last date are what people look for first.
    y -= 16
    half = (w - 6) / 2
    for left, label, value, fill, color in (
        (x, "Fee month", bill.month, k.MIST, k.INK), (x + half + 6, "Pay before or on", _short(bill.due), k.GOLD_LIGHT, k.DEEP),
    ):  # fmt: skip
        c.setFillColor(fill)
        c.roundRect(left, y - 29, half, 29, 5, stroke=0, fill=1)
        k.text(c, label, left + 8, y - 10.5, k.SANS, 6, k.MUTED if fill is k.MIST else k.DEEP)
        k.text(c, value, left + 8, y - 22.5, k.SANS_BOLD, 10, color, fit=half - 16)
    y -= 43
    facts = [
        ("Challan no.", head.number), ("Issue date", _short(head.issued)), ("Student", person.name),
        ("Father" if person.father else "Guardian", person.father or person.guardian),
        ("Class", person.class_name), ("Admission no.", person.ref), ("Roll no.", person.roll),
    ]  # fmt: skip
    for label, value in facts:
        if not k.clean(value):
            continue
        k.text(c, label, x + 2, y, k.SANS, 7, k.MUTED)
        k.text(c, value, x + 66, y, k.SANS_BOLD if label == "Student" else k.SANS_MEDIUM, 7.8, k.INK, fit=w - 68)
        c.setStrokeColor(k.LINE)
        c.setLineWidth(0.4)
        c.line(x, y - 4.2, right, y - 4.2)
        y -= 13.4

    extra = [("Discount", -bill.discount), ("Unpaid from earlier challans", bill.arrears), ("Already paid", -bill.paid)]
    extra = [(label, amount) for label, amount in extra if amount]
    floor, step = 172, 15.0  # the total and everything below it start at a fixed height
    y -= 1
    room = y - 17 - floor - 14 * (len(extra) + bool(extra))
    lines = list(bill.lines)
    if len(lines) * step > room:
        step = max(11.0, room / len(lines))
    if len(lines) * step > room:  # never drop money: the rest is added up in one row
        keep = max(1, int(room / step) - 1)
        rest = lines[keep:]
        lines = [*lines[:keep], (f"Other fees ({len(rest)})", sum(amount for _, amount in rest))]
    c.setFillColor(k.FOREST)
    c.roundRect(x, y - 17, w, 17, 4, stroke=0, fill=1)
    k.text(c, "Description", x + 8, y - 11.4, k.SANS_MEDIUM, 7, k.WHITE)
    k.text(c, "Amount (PKR)", right - 8, y - 11.4, k.SANS_MEDIUM, 7, k.WHITE, "right")
    y -= 17
    for index, (label, amount) in enumerate(lines):
        if index % 2:
            c.setFillColor(k.MIST)
            c.rect(x, y - step, w, step, stroke=0, fill=1)
        k.text(c, label, x + 8, y - step / 2 - 2.7, k.SANS, 7.6, k.INK, fit=w - 84)
        k.text(c, _money(amount), right - 8, y - step / 2 - 2.7, k.SANS_MEDIUM, 7.8, k.INK, "right")
        y -= step
    c.setStrokeColor(k.SAGE)
    c.setLineWidth(0.6)
    c.line(x, y, right, y)
    if extra:
        for label, amount in [("Fees this challan", sum(a for _, a in bill.lines)), *extra]:
            k.text(c, label, x + 8, y - 10, k.SANS, 7.2, k.MUTED)
            shown = f"- {_money(-amount)}" if amount < 0 else _money(amount)
            k.text(c, shown, right - 8, y - 10, k.SANS_MEDIUM, 7.6, k.INK, "right")
            y -= 14

    c.setFillColor(k.FOREST)
    c.roundRect(x, floor - 32, w, 27, 5, stroke=0, fill=1)
    k.text(c, "Total payable", x + 9, floor - 21.5, k.SANS_MEDIUM, 9, k.WHITE)
    k.text(c, f"PKR {_money(bill.payable)}", right - 9, floor - 22.8, k.SANS_BOLD, 13, k.GOLD_LIGHT, "right")
    k.paragraph(c, [k.Span(amount_in_words(bill.payable), k.SERIF_ITALIC, k.INK)], x + 2, floor - 42, w - 4, 8.4, 1.15, max_height=20)
    note = _fill(head.wording, person) if head.wording else (
        "Please pay at the school accounts office before or on the last date, "
        "and keep the parent copy as your record."
    )
    k.paragraph(c, [k.Span(note, k.SANS, k.MUTED)], x + 2, floor - 65, w - 4, 6.4, 1.4, max_height=44)
    c.setStrokeColor(k.MUTED)
    c.setLineWidth(0.5)
    for left, label in ((x + 2, "Paid by"), (right - 102, "Received by (sign and stamp)")):
        c.line(left, 56, left + 100, 56)
        k.text(c, label, left + 50, 48, k.SANS, 5.8, k.MUTED, "center")
    if re.fullmatch(r"[ -~]{1,40}", head.number):
        bar = code128.Code128(head.number, barHeight=15, barWidth=0.7, quiet=False)
        if bar.width > w - 40:
            bar = code128.Code128(head.number, barHeight=15, barWidth=0.7 * (w - 40) / bar.width, quiet=False)
        c.setFillColor(k.INK)
        bar.drawOn(c, x + w / 2 - bar.width / 2, 24)
        k.text(c, head.number, x + w / 2, 16.5, k.SANS, 5.4, k.INK, "center", fit=w - 20)
    word = {"paid": "PAID", "void": "CANCELLED"}.get(bill.status)
    if word and not bill.payable:
        color = k.SAGE if word == "PAID" else k.HexColor("#B83A3A")
        c.saveState()
        c.translate(x + w / 2, floor + 48)
        c.rotate(14)
        size = 25
        half = k.width(word, k.SANS_BOLD, size, 2) / 2 + 12
        c.setStrokeColor(color)
        c.setStrokeAlpha(0.75)
        c.setFillAlpha(0.75)
        c.setLineWidth(2)
        c.roundRect(-half, -10, half * 2, 37, 6, stroke=1, fill=0)
        k.text(c, word, 0, 0, k.SANS_BOLD, size, color, "center", spacing=2)
        c.restoreState()


def challan(head: Letterhead, person: Person, bill: Challan) -> bytes:
    """One A4 page, turned sideways, with three copies to cut apart."""
    size = landscape(A4)
    third = size[0] / 3

    def draw(c: Canvas) -> None:
        for index, copy in enumerate(("Bank / Cashier Copy", "School Copy", "Parent Copy")):
            _challan_copy(c, head, person, bill, copy, index * third + 14, third - 28)
        c.setStrokeColor(k.MUTED)
        c.setLineWidth(0.6)
        c.setDash(3, 3)
        for index in (1, 2):
            c.line(index * third, 8, index * third, size[1] - 8)
        c.setDash()
        _end_page(c, head, size)

    return _document(head, size, person.name, draw)


def payslip(
    head: Letterhead, person: Person, *, month: str, paid_on: date | None,
    earned: list[tuple[str, int]], taken: list[tuple[str, int]], net: int,
) -> bytes:  # fmt: skip
    """One month's pay for one member of staff. Money is in paisa."""
    w, h = A4
    left, right, gap = 46, w - 46, 16
    half = (right - left - gap) / 2

    def draw(c: Canvas) -> None:
        y = _page_header(c, head, w, h) - 34
        k.text(c, head.title, left, y, k.TITLE, 20, k.FOREST, fit=300)
        k.text(c, month, right, y + 1, k.SANS_MEDIUM, 11, k.GOLD_DARK, "right", fit=190)
        y = _facts(
            c,
            [("Name", person.name), ("Employee no.", person.ref), ("Post", person.designation),
             ("Salary month", month), ("Posted on", day(paid_on)), ("Date of joining", day(person.joined))],
            left, y - 18, right - left,
        ) - 24  # fmt: skip
        rows = max(len(earned), len(taken))
        for x, title, lines in ((left, "Earnings", earned), (left + half + gap, "Deductions", taken)):
            end = x + half
            line = _table_head(c, y, x, end, [(title, x + 12, "left"), ("PKR", end - 12, "right")])
            for index in range(rows):
                if index % 2:
                    c.setFillColor(k.MIST)
                    c.rect(x, line - 25, half, 25, stroke=0, fill=1)
                if index < len(lines):
                    k.text(c, lines[index][0], x + 12, line - 16, k.SANS, 9.2, fit=half - 110)
                    k.text(c, _money(lines[index][1]), end - 12, line - 16, k.SANS_MEDIUM, 9.2, k.INK, "right")
                line -= 25
            c.setStrokeColor(k.SAGE)
            c.setLineWidth(0.8)
            c.line(x, line, end, line)
            k.text(c, f"Total {title.lower()}", x + 12, line - 17, k.SANS_BOLD, 9.4)
            k.text(c, _money(sum(amount for _, amount in lines)), end - 12, line - 17, k.SANS_BOLD, 9.6, k.INK, "right")
        y -= 22 + rows * 25 + 46
        c.setFillColor(k.FOREST)
        c.roundRect(left, y - 46, right - left, 46, 8, stroke=0, fill=1)
        k.text(c, "Net pay", left + 18, y - 28, k.SANS_MEDIUM, 12, k.WHITE)
        k.text(c, f"PKR {_money(net)}", right - 18, y - 30, k.SANS_BOLD, 19, k.GOLD_LIGHT, "right")
        k.text(c, amount_in_words(net), left + 2, y - 64, k.SERIF_ITALIC, 12, k.INK, fit=right - left - 4)
        k.text(c, "This payslip is private to the person named above.", left + 2, y - 84, k.SANS, 8, k.MUTED)
        k.stamp_place(c, left + 46, 112, 36)
        k.signature(c, right - 85, 106, 170, head.signer, head.role)
        _page_footer(c, head, w)
        _end_page(c, head, A4)

    return _document(head, A4, person.name, draw)


def render(doc_type: str, head: Letterhead, person: Person, remarks: str = "") -> bytes:
    """Draw any document that needs no exam data."""
    if doc_type == "id_card":
        return id_card(head, person)
    if doc_type == "leaving_certificate":
        return leaving_certificate(head, person, remarks)
    if doc_type == "admission_letter":
        return admission_letter(head, person, remarks)
    if doc_type == "exam_slip":
        return exam_slip(head, person)
    return certificate(doc_type, head, person, remarks)


def sample(doc_type: str, head: Letterhead) -> bytes:
    """A made-up example of a design, marked SAMPLE."""
    head.sample, head.number = True, "SAMPLE-0001"
    year = head.issued.year
    person = Person(
        name="Ayesha Khan", ref="A-1042", class_name="Grade 7 - Section A", roll="12", father="Imran Khan",
        gender="female", born=date(year - 13, 3, 14), joined=date(year - 3, 4, 1), valid_until=date(year + 1, 3, 31),
    )  # fmt: skip
    if doc_type == "staff_experience":
        person = Person(name="Ayesha Khan", ref="EMP-014", staff=True, designation="Senior Teacher", joined=date(year - 5, 4, 1))
    if doc_type == "leaving_certificate":
        person.active, person.left = False, head.issued
    if doc_type == "report_card":
        rows = [("English", 78, 20), ("Urdu", 84, 15), ("Mathematics", 91, 20), ("Science", 73, 15), ("Islamiat", 88, 15), ("Computer", 95, 15)]  # fmt: skip
        parts = [{"title": t, "obtained": m, "max_marks": 100, "weight_percent": p} for t, m, p in rows]
        return report_card(
            head, person, exam="First Term", percentage="84.8", grade="A", components=parts,
            attendance={"P": 92, "L": 3, "H": 1, "LV": 2, "A": 2}, comment="A thoughtful and hard-working student.",
        )  # fmt: skip
    if doc_type == "exam_slip":
        papers = [(date(year + 1, 3, 2 + n), t, "exam", f"Room {n + 1}") for n, t in enumerate(("English", "Urdu", "Mathematics"))]
        return exam_slip(head, person, exam="First Term", papers=papers)
    if doc_type == "challan":
        lines = [("Tuition Fee", 400_000), ("Computer Lab Fee", 50_000), ("Library Fee", 20_000), ("Sports Fee", 30_000)]
        due = date(year, head.issued.month, 28)
        return challan(head, person, Challan(f"{head.issued:%B %Y}", due, lines, discount=50_000, arrears=100_000))
    return render(doc_type, head, person)
