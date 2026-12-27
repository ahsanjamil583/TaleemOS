"""Drawing helpers shared by the printed cards and certificates.

Text is always placed word by word with our own code. Names and remarks typed by
people are never read as markup, so nothing in them can load a file or a link.
"""

import io
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock

import arabic_reshaper
import pypdfium2 as pdfium
from bidi import get_display
from PIL import Image
from reportlab.lib.colors import Color, HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

# PDFium allows one caller at a time in the whole program, so share the register reader's lock.
from app.modules.imports.ocr_engine import _pdf_lock as PDFIUM_LOCK

FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
TITLE, TITLE_LIGHT = "PlayfairDisplaySC-Bold", "PlayfairDisplaySC-Regular"
SERIF, SERIF_BOLD, SERIF_ITALIC = "CrimsonText-Regular", "CrimsonText-SemiBold", "CrimsonText-Italic"
SANS, SANS_MEDIUM, SANS_BOLD = "Poppins-Regular", "Poppins-Medium", "Poppins-SemiBold"
SCRIPT = "GreatVibes-Regular"
URDU, URDU_BOLD = "Amiri-Regular", "Amiri-Bold"
BOLD_FONTS = {TITLE, SERIF_BOLD, SANS_MEDIUM, SANS_BOLD}
ALL_FONTS = (
    TITLE, TITLE_LIGHT, SERIF, SERIF_BOLD, SERIF_ITALIC, SANS, SANS_MEDIUM, SANS_BOLD, SCRIPT, URDU, URDU_BOLD,
)  # fmt: skip

FOREST, DEEP, SAGE = HexColor("#2A4539"), HexColor("#1B3026"), HexColor("#5E836C")
GOLD, GOLD_LIGHT, GOLD_DARK = HexColor("#B8923A"), HexColor("#E3C878"), HexColor("#8A6A22")
INK, MUTED, LINE = HexColor("#1F2A25"), HexColor("#66736C"), HexColor("#D9DFDA")
MIST, IVORY, WHITE = HexColor("#F2F5F2"), HexColor("#FFFDF7"), HexColor("#FFFFFF")

RENDER_LOCK = Lock()  # ReportLab keeps font state in module globals
_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")


@lru_cache
def load_fonts() -> None:
    for name in ALL_FONTS:
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / f"{name}.ttf")))


@lru_cache
def _glyphs(font: str) -> frozenset[int]:
    return frozenset(pdfmetrics.getFont(font).face.charToGlyph)


def clean(value: object) -> str:
    return " ".join(str(value or "").split())


def _shape(text: str, font: str) -> tuple[str, str]:
    """Return the text ready to draw, and a font that has its letters."""
    if _ARABIC.search(text):
        return get_display(arabic_reshaper.reshape(text)), URDU_BOLD if font in BOLD_FONTS else URDU
    if any(ord(ch) not in _glyphs(font) for ch in text):
        for other in (SERIF_BOLD if font in BOLD_FONTS else SERIF, SANS, URDU):
            if all(ord(ch) in _glyphs(other) for ch in text):
                return text, other
        text = "".join(ch if ord(ch) in _glyphs(font) else "?" for ch in text)
    return text, font


def width(text: str, font: str, size: float, spacing: float = 0) -> float:
    shaped, face = _shape(text, font)
    return pdfmetrics.stringWidth(shaped, face, size) + spacing * max(0, len(shaped) - 1)


def text(
    c: Canvas,
    value: object,
    x: float,
    y: float,
    font: str = SANS,
    size: float = 10,
    color: Color = INK,
    align: str = "left",
    fit: float | None = None,
    spacing: float = 0,
) -> float:
    """Draw one line. With `fit`, shrink it, and shorten it only as a last resort."""
    line = clean(value)
    if not line:
        return 0
    if fit:
        smallest = size * 0.62
        while size > smallest and width(line, font, size, spacing) > fit:
            size -= 0.25
        if width(line, font, size, spacing) > fit:
            while len(line) > 1 and width(line + "…", font, size, spacing) > fit:
                line = line[:-1].rstrip()
            line += "…"
    shaped, face = _shape(line, font)
    w = width(line, font, size, spacing)
    left = x - w / 2 if align == "center" else x - w if align == "right" else x
    c.setFillColor(color)
    c.setFont(face, size)
    c.drawString(left, y, shaped, charSpace=spacing)
    return w


@dataclass(frozen=True)
class Span:
    text: str
    font: str = SERIF
    color: Color = INK


def _lines(spans: list[Span], size: float, max_width: float) -> list[list[Span]]:
    words = [Span(w, s.font, s.color) for s in spans for w in clean(s.text).split(" ") if w]
    gap = size * 0.26
    pieces: list[Span] = []
    for word in words:  # a single word wider than the line is cut into parts
        rest = word.text
        while width(rest, word.font, size) > max_width and len(rest) > 1:
            cut = len(rest)
            while cut > 1 and width(rest[:cut], word.font, size) > max_width:
                cut -= 1
            pieces.append(Span(rest[:cut], word.font, word.color))
            rest = rest[cut:]
        pieces.append(Span(rest, word.font, word.color))
    lines: list[list[Span]] = [[]]
    used = 0.0
    for word in pieces:
        w = width(word.text, word.font, size)
        if lines[-1] and word.text[0] not in ".,;:" and used + gap + w > max_width:
            lines.append([])
            used = 0
        used += w + (gap if lines[-1] else 0)
        lines[-1].append(word)
    return [line for line in lines if line]


def _phrases(line: list[Span]) -> list[Span]:
    """Join neighbouring Urdu words, so a phrase reads from right to left as a whole."""
    out: list[Span] = []
    for word in line:
        last = out[-1] if out else None
        if last and _ARABIC.search(word.text) and _ARABIC.search(last.text) and last.font == word.font:
            out[-1] = Span(f"{last.text} {word.text}", word.font, word.color)
        else:
            out.append(word)
    return out


def paragraph(
    c: Canvas,
    spans: list[Span],
    x: float,
    y: float,
    max_width: float,
    size: float = 12,
    leading: float = 1.45,
    align: str = "left",
    max_height: float | None = None,
) -> float:
    """Draw wrapped text from `y` down and return the y below it. Shrinks to fit `max_height`."""
    lines = _lines(spans, size, max_width)
    while max_height and len(lines) * size * leading > max_height and size > 6:
        size -= 0.25
        lines = _lines(spans, size, max_width)
    if max_height:
        room = max(1, int(max_height / (size * leading)))
        if len(lines) > room:
            last = lines[room - 1][-1]
            lines = lines[:room]
            lines[-1][-1] = Span(last.text + "…", last.font, last.color)
    gap = size * 0.26
    for line in lines:
        parts = _phrases(line)
        gaps = [0 if p.text[0] in ".,;:" else gap for p in parts]
        gaps[0] = 0
        total = sum(width(p.text, p.font, size) for p in parts) + sum(gaps)
        left = x + (max_width - total) / 2 if align == "center" else x + max_width - total if align == "right" else x
        for part, before in zip(parts, gaps):
            left += before
            left += text(c, part.text, left, y, part.font, size, part.color)
        y -= size * leading
    return y


def open_logo(raw: bytes | None) -> ImageReader | None:
    """Re-encode the uploaded picture; anything unreadable falls back to the drawn crest."""
    if not raw:
        return None
    try:
        with Image.open(io.BytesIO(raw), formats=("PNG", "JPEG")) as picture:
            if picture.width * picture.height > 40_000_000:
                return None
            picture.thumbnail((700, 700))
            out = io.BytesIO()
            picture.convert("RGBA").save(out, "PNG")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
    out.seek(0)
    return ImageReader(out)


def initials(name: str) -> str:
    words = [w for w in re.split(r"[^\w]+", name) if w and w.lower() not in {"the", "of", "and"}]
    return "".join(w[0] for w in words[:2]).upper() or "S"


def _shield(c: Canvas, cx: float, cy: float, h: float):
    w, p = h * 0.84, c.beginPath()
    top, left, right = cy + h / 2, cx - w / 2, cx + w / 2
    p.moveTo(cx, top)
    p.curveTo(cx + w * 0.2, top - h * 0.09, right - w * 0.08, top - h * 0.1, right, top - h * 0.1)
    p.curveTo(right, cy - h * 0.12, right - w * 0.12, cy - h * 0.34, cx, cy - h / 2)
    p.curveTo(left + w * 0.12, cy - h * 0.34, left, cy - h * 0.12, left, top - h * 0.1)
    p.curveTo(left + w * 0.08, top - h * 0.1, cx - w * 0.2, top - h * 0.09, cx, top)
    p.close()
    return p


def crest(c: Canvas, school: str, logo: ImageReader | None, cx: float, cy: float, h: float) -> None:
    """The school's logo, or a shield with its initials."""
    if logo:
        iw, ih = logo.getSize()
        scale = h / max(iw, ih)
        c.drawImage(logo, cx - iw * scale / 2, cy - ih * scale / 2, iw * scale, ih * scale, mask="auto")
        return
    c.saveState()
    c.setFillColor(GOLD)
    c.drawPath(_shield(c, cx, cy, h), stroke=0, fill=1)
    c.setFillColor(IVORY)
    c.drawPath(_shield(c, cx, cy, h * 0.93), stroke=0, fill=1)
    c.setFillColor(FOREST)
    c.drawPath(_shield(c, cx, cy, h * 0.86), stroke=0, fill=1)
    text(c, initials(school), cx, cy - h * 0.02, TITLE, h * 0.34, GOLD_LIGHT, "center", fit=h * 0.6)
    book(c, cx, cy - h * 0.22, h * 0.26, GOLD_LIGHT)
    c.restoreState()


def book(c: Canvas, cx: float, cy: float, w: float, color: Color) -> None:
    c.setStrokeColor(color)
    c.setLineWidth(w * 0.07)
    c.setLineJoin(1)
    for side in (-1, 1):
        p = c.beginPath()
        p.moveTo(cx, cy + w * 0.16)
        p.curveTo(cx + side * w * 0.15, cy + w * 0.3, cx + side * w * 0.35, cy + w * 0.28, cx + side * w / 2, cy + w * 0.22)
        p.lineTo(cx + side * w / 2, cy - w * 0.16)
        p.curveTo(cx + side * w * 0.35, cy - w * 0.1, cx + side * w * 0.15, cy - w * 0.08, cx, cy - w * 0.22)
        p.close()
        c.drawPath(p, stroke=1, fill=0)


def rosette(c: Canvas, cx: float, cy: float, r: float, color: Color, alpha: float = 0.12, rings: int = 9) -> None:
    """Fine interlaced lines, like those on banknotes, behind the text."""
    c.saveState()
    c.setStrokeColor(color)
    c.setStrokeAlpha(alpha)
    c.setLineWidth(0.4)
    for ring in range(rings):
        p, base = c.beginPath(), r * (0.5 + 0.05 * ring)
        swing = r * 0.09 * (1 if ring % 2 else -1)
        for step in range(361):
            angle = math.radians(step)
            radius = base + swing * math.cos(16 * angle)
            point = (cx + radius * math.cos(angle), cy + radius * math.sin(angle))
            p.lineTo(*point) if step else p.moveTo(*point)
        c.drawPath(p)
    c.restoreState()


def seal(c: Canvas, cx: float, cy: float, r: float, ring: str) -> None:
    """A gold seal with ribbons and words around it."""
    c.saveState()
    for side in (-1, 1):
        p = c.beginPath()
        p.moveTo(cx + side * r * 0.1, cy - r * 0.5)
        p.lineTo(cx + side * r * 0.72, cy - r * 0.55)
        p.lineTo(cx + side * r * 0.92, cy - r * 1.85)
        p.lineTo(cx + side * r * 0.58, cy - r * 1.62)
        p.lineTo(cx + side * r * 0.3, cy - r * 1.9)
        p.close()
        c.setFillColor(FOREST if side < 0 else DEEP)
        c.drawPath(p, stroke=0, fill=1)
    p = c.beginPath()
    for step in range(80):
        radius = r if step % 2 else r * 0.93
        point = (cx + radius * math.cos(step * math.pi / 40), cy + radius * math.sin(step * math.pi / 40))
        p.lineTo(*point) if step else p.moveTo(*point)
    p.close()
    c.saveState()
    c.clipPath(p, stroke=0, fill=0)
    c.linearGradient(cx - r, cy + r, cx + r, cy - r, (GOLD_LIGHT, GOLD, GOLD_LIGHT, GOLD_DARK), (0, 0.4, 0.62, 1))
    c.restoreState()
    c.setStrokeColor(IVORY)
    c.setLineWidth(r * 0.025)
    c.circle(cx, cy, r * 0.84, stroke=1, fill=0)
    c.setFillColor(FOREST)
    c.circle(cx, cy, r * 0.52, stroke=1, fill=1)
    size, words = r * 0.19, f"{ring} • {ring} • "
    c.setFillColor(DEEP)
    c.setFont(SANS_BOLD, size)
    for index, ch in enumerate(words):
        angle = 90 - index * 360 / len(words)
        c.saveState()
        c.translate(cx + r * 0.61 * math.cos(math.radians(angle)), cy + r * 0.61 * math.sin(math.radians(angle)))
        c.rotate(angle - 90)
        c.drawCentredString(0, 0, ch)
        c.restoreState()
    star(c, cx, cy, r * 0.34, GOLD_LIGHT)
    c.restoreState()


def star(c: Canvas, cx: float, cy: float, r: float, color: Color) -> None:
    p = c.beginPath()
    for step in range(10):
        radius, angle = r if step % 2 == 0 else r * 0.42, math.radians(90 + step * 36)
        point = (cx + radius * math.cos(angle), cy + radius * math.sin(angle))
        p.lineTo(*point) if step else p.moveTo(*point)
    p.close()
    c.setFillColor(color)
    c.drawPath(p, stroke=0, fill=1)


def diamond_rule(c: Canvas, cx: float, y: float, w: float, color: Color = GOLD) -> None:
    c.setStrokeColor(color)
    c.setLineWidth(0.8)
    c.line(cx - w / 2, y, cx - 9, y)
    c.line(cx + 9, y, cx + w / 2, y)
    c.setFillColor(color)
    for offset, r in ((-6, 1.4), (0, 3), (6, 1.4)):
        p = c.beginPath()
        p.moveTo(cx + offset, y + r)
        p.lineTo(cx + offset + r, y)
        p.lineTo(cx + offset, y - r)
        p.lineTo(cx + offset - r, y)
        p.close()
        c.drawPath(p, stroke=0, fill=1)


def frame(c: Canvas, w: float, h: float) -> None:
    """Paper tint and a green and gold border with stepped corners."""
    c.setFillColor(IVORY)
    c.rect(0, 0, w, h, stroke=0, fill=1)
    c.setStrokeColor(FOREST)
    c.setLineWidth(9)
    c.rect(20, 20, w - 40, h - 40)
    c.setStrokeColor(GOLD)
    c.setLineWidth(1.4)
    c.rect(28.5, 28.5, w - 57, h - 57)

    def stepped(inset: float, notch: float, line: float) -> None:
        c.setLineWidth(line)
        p = c.beginPath()
        a, b, n = inset, h - inset, notch
        r = w - inset
        points = [
            (a + 2 * n, a), (r - 2 * n, a), (r - 2 * n, a + n), (r - n, a + n), (r - n, a + 2 * n), (r, a + 2 * n),
            (r, b - 2 * n), (r - n, b - 2 * n), (r - n, b - n), (r - 2 * n, b - n), (r - 2 * n, b), (a + 2 * n, b),
            (a + 2 * n, b - n), (a + n, b - n), (a + n, b - 2 * n), (a, b - 2 * n), (a, a + 2 * n),
            (a + n, a + 2 * n), (a + n, a + n), (a + 2 * n, a + n),
        ]  # fmt: skip
        p.moveTo(*points[0])
        for point in points[1:]:
            p.lineTo(*point)
        p.close()
        c.drawPath(p)

    stepped(36, 9, 0.9)
    c.setStrokeColor(SAGE)
    stepped(40, 9, 0.4)
    for x in (41, w - 41):
        for y in (41, h - 41):
            star(c, x, y, 5.2, GOLD)


def signature(c: Canvas, cx: float, y: float, w: float, name: str, role: str) -> None:
    c.setStrokeColor(INK)
    c.setLineWidth(0.7)
    c.line(cx - w / 2, y, cx + w / 2, y)
    if name:
        text(c, name, cx, y - 14, SERIF_BOLD, 12.5, INK, "center", fit=w)
        text(c, role, cx, y - 26, SANS, 8, MUTED, "center", fit=w)
    else:
        text(c, role, cx, y - 14, SANS_MEDIUM, 9, INK, "center", fit=w)


def stamp_place(c: Canvas, cx: float, cy: float, r: float) -> None:
    c.saveState()
    c.setStrokeColor(SAGE)
    c.setLineWidth(0.7)
    c.setDash(2, 2.5)
    c.circle(cx, cy, r)
    c.restoreState()
    text(c, "School stamp", cx, cy - 3, SANS, 7.5, MUTED, "center")


def sample_mark(c: Canvas, w: float, h: float, word: str = "SAMPLE") -> None:
    c.saveState()
    c.translate(w / 2, h / 2)
    c.rotate(math.degrees(math.atan2(h, w)))
    faint = Color(0.72, 0.23, 0.23, alpha=0.13)
    text(c, word, 0, -min(w, h) * 0.09, SANS_BOLD, min(w, h) * 0.25, faint, "center", spacing=2)
    c.restoreState()


def signature_small(c: Canvas, cx: float, y: float, w: float, name: str, role: str) -> None:
    c.setStrokeColor(MUTED)
    c.setLineWidth(0.5)
    c.line(cx - w / 2, y, cx + w / 2, y)
    text(c, name or role, cx, y - 8, SANS_MEDIUM, 6, INK, "center", fit=w)
    if name:
        text(c, role, cx, y - 14.5, SANS, 5, MUTED, "center", fit=w)


def picture(pdf: bytes) -> bytes:
    """All pages side by side as one PNG, for showing on screen."""
    with PDFIUM_LOCK:
        document = pdfium.PdfDocument(pdf)
        try:
            pages = [page.render(scale=1200 / max(page.get_size())).to_pil() for page in document]
        finally:
            document.close()
    gap = 24
    sheet = Image.new("RGB", (sum(p.width for p in pages) + gap * (len(pages) - 1), max(p.height for p in pages)), "white")
    left = 0
    for page in pages:
        sheet.paste(page, (left, 0))
        left += page.width + gap
    out = io.BytesIO()
    sheet.save(out, "PNG")
    return out.getvalue()
