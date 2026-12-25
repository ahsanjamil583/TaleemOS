import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET

_CELL_REF_RE = re.compile(r"^([A-Z]+)(\d+)$")
_PHONE_CLEAN_RE = re.compile(r"[\s\-().]+")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _col_index(col_letters: str) -> int:
    idx = 0
    for ch in col_letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _parse_csv(raw_bytes: bytes) -> tuple[list[str], list[dict[str, str]]]:
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV file must be UTF-8 encoded") from exc

    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        raise ValueError("CSV file is empty")

    headers = [h.strip() for h in rows[0]]
    if not any(headers):
        raise ValueError("CSV header row is empty")

    records: list[dict[str, str]] = []
    for raw_row in rows[1:]:
        if not any(cell.strip() for cell in raw_row):
            continue
        padded = raw_row + [""] * max(0, len(headers) - len(raw_row))
        records.append({headers[i]: padded[i].strip() for i in range(len(headers)) if headers[i]})
    return [h for h in headers if h], records


def _read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    strings: list[str] = []
    for si in root.findall(f"{ns}si"):
        parts = [t.text or "" for t in si.iter(f"{ns}t")]
        strings.append("".join(parts))
    return strings


def _parse_xlsx(raw_bytes: bytes) -> tuple[list[str], list[dict[str, str]]]:
    if not raw_bytes.startswith(b"PK\x03\x04"):
        raise ValueError("Invalid XLSX file signature")

    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            sheet_names = sorted(
                name
                for name in zf.namelist()
                if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")
            )
            if not sheet_names:
                raise ValueError("XLSX workbook contains no worksheets")

            shared_strings = _read_shared_strings(zf)
            sheet_root = ET.fromstring(zf.read(sheet_names[0]))
    except zipfile.BadZipFile as exc:
        raise ValueError("Corrupted XLSX archive") from exc
    except ET.ParseError as exc:
        raise ValueError("Malformed XLSX XML content") from exc

    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    parsed_rows: list[list[str]] = []

    for row_el in sheet_root.findall(f".//{ns}sheetData/{ns}row"):
        row_cells: dict[int, str] = {}
        max_col = -1
        for cell_el in row_el.findall(f"{ns}c"):
            ref = cell_el.attrib.get("r", "")
            match = _CELL_REF_RE.match(ref)
            col_idx = _col_index(match.group(1)) if match else (max_col + 1)
            max_col = max(max_col, col_idx)

            cell_type = cell_el.attrib.get("t", "")
            value = ""
            if cell_type == "s":
                v_el = cell_el.find(f"{ns}v")
                if v_el is not None and v_el.text is not None:
                    ss_idx = int(v_el.text)
                    value = shared_strings[ss_idx] if 0 <= ss_idx < len(shared_strings) else ""
            elif cell_type == "inlineStr":
                parts = [t.text or "" for t in cell_el.iter(f"{ns}t")]
                value = "".join(parts)
            else:
                v_el = cell_el.find(f"{ns}v")
                if v_el is not None and v_el.text is not None:
                    value = v_el.text

            row_cells[col_idx] = value.strip()

        if max_col >= 0:
            parsed_rows.append([row_cells.get(i, "") for i in range(max_col + 1)])

    if not parsed_rows:
        raise ValueError("XLSX worksheet is empty")

    headers = [h.strip() for h in parsed_rows[0]]
    if not any(headers):
        raise ValueError("XLSX header row is empty")

    records: list[dict[str, str]] = []
    for raw_row in parsed_rows[1:]:
        if not any(cell.strip() for cell in raw_row):
            continue
        padded = raw_row + [""] * max(0, len(headers) - len(raw_row))
        records.append({headers[i]: padded[i].strip() for i in range(len(headers)) if headers[i]})
    return [h for h in headers if h], records


def parse_spreadsheet(filename: str, raw_bytes: bytes) -> tuple[str, list[str], list[dict[str, str]]]:
    lower = filename.strip().lower()
    if lower.endswith(".csv"):
        headers, rows = _parse_csv(raw_bytes)
        return "csv", headers, rows
    if lower.endswith(".xlsx"):
        headers, rows = _parse_xlsx(raw_bytes)
        return "xlsx", headers, rows
    raise ValueError("Unsupported file extension; upload .csv or .xlsx")


def normalize_phone(raw_phone: str | None) -> tuple[str | None, str | None]:
    if raw_phone is None:
        return None, None
    cleaned = raw_phone.strip()
    if not cleaned:
        return None, None
    if cleaned.upper().startswith("TEST_CONTACT_"):
        return cleaned, None

    compact = _PHONE_CLEAN_RE.sub("", cleaned)
    has_plus = compact.startswith("+")
    digits = compact[1:] if has_plus else compact
    if not digits.isdigit() or not (7 <= len(digits) <= 15):
        return cleaned, "Invalid phone format"
    return f"+{digits}" if has_plus else digits, None


def mask_phone(phone: str | None) -> str | None:
    if phone is None or not phone:
        return None
    if phone.upper().startswith("TEST_CONTACT_"):
        return phone
    if len(phone) <= 4:
        return "*" * len(phone)
    prefix = phone[:4] if len(phone) >= 8 else phone[:2]
    suffix = phone[-3:]
    masked_len = max(2, len(phone) - len(prefix) - len(suffix))
    return f"{prefix}{'*' * masked_len}{suffix}"


def sanitize_csv_cell(value: str | None) -> str:
    if value is None:
        return ""
    text = str(value)
    stripped = text.lstrip()
    if text.startswith(_FORMULA_PREFIXES) or stripped.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text
