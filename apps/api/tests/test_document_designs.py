"""The printed cards and certificates, drawn without a database."""

import io
from datetime import date

import pytest
from PIL import Image
from pypdf import PdfReader

from app.modules.documents import designs, kit

TYPES = list(designs.TITLES)
LONG = "Muhammad Abdul Rehman Siddiqui Chaudhry of the Very Long Family Name Indeed " * 2


def head(doc_type="id_card", school="Light School Attock", **more) -> designs.Letterhead:
    return designs.Letterhead(school, designs.TITLES[doc_type], number="CERT-1", signer="Muhammad Kashif", **more)


def words(pdf: bytes) -> str:
    return " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages).split())


def pages(pdf: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf)).pages)


@pytest.mark.parametrize("doc_type", TYPES)
def test_every_design_draws_and_embeds_its_fonts(doc_type) -> None:
    pdf = designs.sample(doc_type, head(doc_type))
    seen = words(pdf)
    assert "SAMPLE" in seen
    assert "Muhammad Kashif" in seen or doc_type == "challan"  # the cashier signs a challan
    for page in PdfReader(io.BytesIO(pdf)).pages:
        for font in page["/Resources"].get("/Font", {}).values():
            font = font.get_object()
            if font["/BaseFont"] != "/Helvetica":  # ReportLab always lists it, unused
                assert "/FontFile2" in font["/FontDescriptor"]


def test_id_card_is_card_sized_with_two_sides() -> None:
    pdf = designs.id_card(head(), designs.Person("Hassan Raza", "TEST-003", class_name="Grade 7", roll="4"))
    reader = PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) == 2
    size = [round(float(v) / 72 * 25.4, 1) for v in reader.pages[0].mediabox[2:]]
    assert size == [54.0, 85.6]
    assert "SAMPLE" not in words(pdf) and "Header:" not in words(pdf)


@pytest.mark.parametrize("doc_type", TYPES)
def test_long_urdu_and_markup_text_is_only_text(doc_type) -> None:
    for name in (LONG, "محمد کاشف", '<img src="http://127.0.0.1/x"/> & <b>', "李小龙 😀", "x" * 200):
        person = designs.Person(name, name[:60], father=name, class_name=name, roll="1", designation=name)
        letter = head(doc_type, school=name, wording=name if doc_type == "id_card" else "")
        if doc_type == "report_card":
            parts = [{"title": name, "obtained": "ABSENT", "max_marks": "50.00", "weight_percent": "10"}]
            pdf = designs.report_card(
                letter, person, exam=name, percentage="0", grade="F", components=parts, attendance={}, comment=name * 5
            )
            assert pages(pdf) == 1
        elif doc_type == "challan":
            letter.wording = name * 3
            pdf = designs.challan(letter, person, designs.Challan(name, date(2027, 4, 10), [(name, 10**11)] * 30))
            assert pages(pdf) == 1
        else:
            pdf = designs.render(doc_type, letter, person, name * 3)
            assert pages(pdf) == (2 if doc_type == "id_card" else 1)
        assert all(
            "/URI" not in str(annot.get_object())
            for page in PdfReader(io.BytesIO(pdf)).pages
            for annot in (page.get("/Annots") or [])
        )


def test_long_tables_go_on_to_more_pages_without_losing_rows() -> None:
    parts = [{"title": f"Paper {n}", "obtained": "40.00", "max_marks": "50.00", "weight_percent": "2"} for n in range(45)]
    pdf = designs.report_card(
        head("report_card"), designs.Person("A", "1"), exam="E", percentage="80", grade="A",
        components=parts, attendance={"P": 3}, comment="Good",
    )  # fmt: skip
    assert pages(pdf) >= 2
    assert all(f"Paper {n}" in words(pdf) for n in range(45))
    papers = [(date(2027, 3, 1), f"Paper {n}", "exam", "") for n in range(40)]
    slip = designs.exam_slip(head("exam_slip"), designs.Person("A", "1"), exam="E", papers=papers)
    assert all(f"Paper {n}" in words(slip) for n in range(40))


def test_wording_header_and_signature_are_understood() -> None:
    assert designs.split_header("Light School - Identification Card", "id_card") == ("Light School", "Identification Card")
    assert designs.split_header("City School - Lahore Campus", "id_card") == ("City School - Lahore Campus", "Identity Card")
    assert designs.split_signature("  Muhammad Kashif (Principal)") == ("Muhammad Kashif", "Principal")
    assert designs.split_signature("Principal") == ("", "Principal")
    person = designs.Person("Sana Iqbal", "A-9", class_name="Grade 8", father="Iqbal Ahmed", gender="female")
    seen = words(designs.certificate("character_certificate", head(wording="{name} of {class} {other}"), person))
    assert "Sana Iqbal of Grade 8 {other}" in seen and "daughter of" in seen
    plain = words(designs.certificate("character_certificate", head(), designs.Person("Sana", "A-9", father="Iqbal")))
    assert "child of" in plain


def test_a_broken_logo_falls_back_to_the_crest() -> None:
    assert kit.open_logo(b"not a picture") is None and kit.open_logo(None) is None
    out = io.BytesIO()
    Image.new("RGBA", (900, 300), "red").save(out, "PNG")
    logo = kit.open_logo(out.getvalue())
    pdf = designs.id_card(head(logo=logo), designs.Person("A", "1"))
    assert PdfReader(io.BytesIO(pdf)).pages[0].images


def test_challan_has_three_copies_and_adds_up() -> None:
    lines = [(f"Fee {n}", 10_050) for n in range(30)]
    bill = designs.Challan("April 2027", date(2027, 4, 10), lines, discount=1_500, arrears=50_000, paid=100_000)
    assert bill.payable == 30 * 10_050 - 1_500 - 100_000 + 50_000 == 250_000
    seen = words(designs.challan(head("challan"), designs.Person("Sarim Khan", "A001"), bill))
    assert all(copy in seen for copy in ("Bank / Cashier Copy", "School Copy", "Parent Copy"))
    assert seen.count("PKR 2,500") == 3 and seen.count("10 Apr 2027") == 3
    assert "Other fees (" in seen and "3,015" in seen, "fees that do not fit are added up, not dropped"
    paid = designs.Challan("April 2027", date(2027, 4, 10), [("Fee", 5_000)], paid=5_000, status="paid")
    assert "PAID" in words(designs.challan(head("challan"), designs.Person("A", "1"), paid))
    void = designs.Challan("April 2027", date(2027, 4, 10), [("Fee", 5_000)], status="void")
    assert void.payable == 0 and "CANCELLED" in words(designs.challan(head("challan"), designs.Person("A", "1"), void))


@pytest.mark.parametrize(
    ("paisa", "said"),
    [
        (0, "Rupees Zero Only"),
        (500_000, "Rupees Five Thousand Only"),
        (12_345_650, "Rupees One Lakh Twenty Three Thousand Four Hundred Fifty Six and Fifty Paisa Only"),
        (2_000_001_900, "Rupees Two Crore Nineteen Only"),
    ],
)
def test_amounts_are_said_in_lakh_and_crore(paisa, said) -> None:
    assert designs.amount_in_words(paisa) == said
