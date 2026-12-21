"""Column reconstruction must finish each PDF page before reading the next."""

from pathlib import Path

import pytest
from pypdf import PdfWriter

from resume_radar import extract
from test_resume_radar import write_blocks_pdf


@pytest.mark.parametrize("reverse_input", [False, True])
def test_columns_keep_each_pages_header_body_and_footer_together(reverse_input):
    lines = []
    expected = []
    for page in (0, 2):  # Page IDs need not be contiguous.
        texts = [f"page {page} {part}" for part in
                 ("header", "left top", "left bottom", "right", "footer")]
        lines.extend([
            extract.Line(page, 40, 560, -750, texts[0]),
            extract.Line(page, 40, 250, -700, texts[1]),
            extract.Line(page, 40, 250, -650, texts[2]),
            extract.Line(page, 350, 560, -700, texts[3]),
            extract.Line(page, 40, 560, -600, texts[4]),
        ])
        expected.extend(texts)
    if reverse_input:
        lines.reverse()

    assert extract.order_columns(lines, 300).splitlines() == expected


def test_spanning_only_page_stays_between_columnar_pages():
    lines = [
        extract.Line(0, 40, 250, -700, "first left"),
        extract.Line(0, 350, 560, -700, "first right"),
        extract.Line(1, 40, 560, -650, "middle bottom"),
        extract.Line(1, 40, 560, -750, "middle top"),
        extract.Line(2, 40, 250, -700, "last left"),
        extract.Line(2, 350, 560, -700, "last right"),
    ]
    assert extract.order_columns(lines, 300).splitlines() == [
        "first left", "first right", "middle top", "middle bottom",
        "last left", "last right",
    ]


def test_empty_columns_produce_no_text():
    assert extract.order_columns([], 300) == ""


def test_wrapped_bullet_continues_from_previous_pages_right_column():
    lines = [
        extract.Line(0, 40, 250, -700, "- Built indexing service"),
        extract.Line(0, 350, 560, -700, "- Tested 20 parser cases"),
        extract.Line(1, 40, 250, -700, "using Python and Docker"),
        extract.Line(1, 40, 250, -650, "- Deployed 3 worker nodes"),
    ]
    assert extract.collect_bullets(extract.order_columns(lines, 300)) == [
        "Built indexing service",
        "Tested 20 parser cases using Python and Docker",
        "Deployed 3 worker nodes",
    ]


@pytest.fixture
def two_page_pdf(tmp_path: Path) -> Path:
    writer = PdfWriter()
    for page in (1, 2):
        path = write_blocks_pdf(tmp_path / f"page-{page}.pdf", [
            (40, 750, [f"PAGE {page} " + "DOCUMENT HEADER " * 5]),
            (40, 700, [
                "EXPERIENCE",
                f"Role {page}, May 2024 - Jul 2024",
                f"- Built left service {page}",
                f"- Tested left service {page}",
                f"- Shipped left service {page}",
            ]),
            (340, 700, [
                "PROJECTS",
                f"Project {page}, Aug 2024 - Dec 2024",
                f"- Built right service {page}",
                f"- Tested right service {page}",
                f"- Shipped right service {page}",
            ]),
            (40, 600, [f"PAGE {page} " + "DOCUMENT FOOTER " * 5]),
        ])
        writer.append(path)
    path = tmp_path / "two-pages.pdf"
    writer.write(path)
    writer.close()
    return path


@pytest.mark.parametrize("hide_poppler", [False, True])
def test_load_two_column_pdf_preserves_page_and_entry_order(
        two_page_pdf, monkeypatch, hide_poppler):
    if hide_poppler:
        monkeypatch.setattr(extract.shutil, "which", lambda command: None)
    doc = extract.load(two_page_pdf)
    assert doc.pages == 2
    assert doc.columns == 2 and doc.columns_resolved
    expected_bullets = [
        f"{verb} {side} service {page}"
        for page in (1, 2)
        for side in ("left", "right")
        for verb in ("Built", "Tested", "Shipped")
    ]
    assert doc.bullets == expected_bullets
    entries = extract.group_entries(doc.layout_text)
    assert [entry.header for entry in entries] == [
        "Role 1, May 2024 - Jul 2024", "Project 1, Aug 2024 - Dec 2024",
        "Role 2, May 2024 - Jul 2024", "Project 2, Aug 2024 - Dec 2024",
    ]
    assert [entry.bullets for entry in entries] == [
        expected_bullets[start:start + 3] for start in range(0, 12, 3)
    ]
    assert doc.layout_text.index("PAGE 1 DOCUMENT FOOTER") < doc.layout_text.index(
        "PAGE 2 DOCUMENT HEADER"
    )
