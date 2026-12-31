"""Safe CSV, minimal OOXML Excel (.xlsx), and A4 PDF report exporters."""

from __future__ import annotations

import csv
import io
import zipfile
from datetime import datetime, timezone
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def sanitize_cell(value: object) -> str:
    """Escape CSV/spreadsheet formula injection characters while preserving UTF-8 / Urdu."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def format_value(value: object, col_type: str = "text") -> str:
    if value is None:
        return ""
    if col_type == "currency_paisa":
        try:
            paisa = int(value)  # type: ignore[arg-type]
            return f"{paisa / 100:,.2f}"
        except (ValueError, TypeError):
            return str(value)
    return str(value)


def build_csv_bytes(
    headers: list[str],
    col_types: list[str],
    rows: list[list[object]],
    totals_row: list[str] | None = None,
) -> bytes:
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM so Excel renders Urdu cleanly
    writer = csv.writer(buf)
    writer.writerow([sanitize_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_cell(format_value(v, t)) for v, t in zip(row, col_types)])
    if totals_row:
        writer.writerow([sanitize_cell(v) for v in totals_row])
    return buf.getvalue().encode("utf-8")


def _col_letter(idx: int) -> str:
    letters = ""
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def build_xlsx_bytes(
    title: str,
    headers: list[str],
    col_types: list[str],
    rows: list[list[object]],
    totals_row: list[str] | None = None,
) -> bytes:
    """Generate a valid minimal OOXML .xlsx file using only Python stdlib."""
    sheet_rows: list[str] = []

    def _cell_xml(r_idx: int, c_idx: int, val: object, c_type: str, is_header: bool = False) -> str:
        ref = f"{_col_letter(c_idx)}{r_idx}"
        if not is_header and c_type in ("number", "currency_paisa") and isinstance(val, (int, float)):
            num = val / 100 if c_type == "currency_paisa" else val
            return f'<c r="{ref}" t="n"><v>{num}</v></c>'
        text = xml_escape(sanitize_cell(format_value(val, c_type)))
        style = ' s="1"' if is_header else ""
        return f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">{text}</t></is></c>'

    header_cells = "".join(_cell_xml(1, i, h, "text", True) for i, h in enumerate(headers))
    sheet_rows.append(f'<row r="1">{header_cells}</row>')

    r_num = 2
    for row in rows:
        cells = "".join(_cell_xml(r_num, i, v, t) for i, (v, t) in enumerate(zip(row, col_types)))
        sheet_rows.append(f'<row r="{r_num}">{cells}</row>')
        r_num += 1
    if totals_row:
        t_cells = "".join(_cell_xml(r_num, i, v, "text", True) for i, v in enumerate(totals_row))
        sheet_rows.append(f'<row r="{r_num}">{t_cells}</row>')

    safe_title = xml_escape((title or "Report")[:31].replace("/", "-").replace("\\", "-"))
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(sheet_rows)}</sheetData>"
        "</worksheet>"
    )
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellXfs count="2"><xf fontId="0"/><xf fontId="1" applyFont="1"/></cellXfs>'
        "</styleSheet>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{safe_title}" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        "</Types>"
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", styles_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return out.getvalue()


def build_pdf_bytes(
    *,
    school_name: str,
    title: str,
    headers: list[str],
    col_types: list[str],
    rows: list[list[object]],
    totals_row: list[str] | None = None,
) -> bytes:
    buf = io.BytesIO()
    pagesize = landscape(A4) if len(headers) > 5 else A4
    doc = SimpleDocTemplate(buf, pagesize=pagesize, leftMargin=28, rightMargin=28, topMargin=32, bottomMargin=32)
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"<b>{xml_escape(school_name)}</b>", styles["Title"]),
        Paragraph(xml_escape(title), styles["Heading2"]),
        Paragraph(
            f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | Rows: {len(rows)}",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]
    data = [headers]
    for row in rows[:1000]:
        data.append([format_value(v, t)[:80] for v, t in zip(row, col_types)])
    if totals_row:
        data.append(totals_row)

    table = Table(data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B4332")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(table)

    def _footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawRightString(pagesize[0] - 28, 16, f"Page {_doc.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
