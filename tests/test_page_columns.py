"""PDF pages choose their own gutters and widths (synthetic documents only)."""

import pytest
from pypdf import PdfWriter, Transformation

from resume_radar import checks, extract
from test_resume_radar import write_blocks_pdf


def page(tmp_path, name, columns, scale=1):
    blocks = [(40, 750, [f"PAGE {name} " + "DOCUMENT HEADER " * 5])]
    if columns == 1:
        blocks += [(40, 700, ["EXPERIENCE"] + [
            f"- Built service {name} number {i} " + "with Python tools " * 5
            for i in range(6)
        ])]
    else:
        for column, x in enumerate([40, 340] if columns == 2 else [40, 240, 440]):
            blocks += [(x, 700, ["PROJECTS"] + [
                f"- Built {name} column {column} item {i}" for i in range(5)
            ])]
    path = write_blocks_pdf(tmp_path / f"{name}.pdf", blocks)
    writer = PdfWriter(clone_from=path)
    result = writer.pages[0]
    if scale != 1:
        result.add_transformation(Transformation().scale(scale))
        result.mediabox.upper_right = (612 * scale, 792 * scale)
    return result


def combine(tmp_path, pages):
    path = tmp_path / "mixed.pdf"
    writer = PdfWriter()
    for item in pages:
        writer.add_page(item)
    writer.write(path)
    writer.close()
    return path


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("hide_poppler", [False, True])
def test_single_column_page_cannot_hide_a_two_column_page(
        tmp_path, monkeypatch, reverse, hide_poppler):
    if hide_poppler:
        monkeypatch.setattr(extract.shutil, "which", lambda command: None)
    pages = [page(tmp_path, "single", 1), page(tmp_path, "double", 2)]
    if reverse:
        pages.reverse()
    path = combine(tmp_path, pages)
    doc = extract.load(path)

    assert doc.pages == 2
    assert doc.columns == 2 and doc.columns_resolved
    single = [f"Built service single number {i} " + "with Python tools " * 5 for i in range(6)]
    double = [f"Built double column {column} item {i}" for column in range(2) for i in range(5)]
    expected = double + single if reverse else single + double
    assert doc.bullets == [b.strip() for b in expected]
    names = ["double", "single"] if reverse else ["single", "double"]
    assert doc.layout_text.index(f"PAGE {names[0]}") < doc.layout_text.index(f"PAGE {names[1]}")


@pytest.mark.parametrize("reverse", [False, True])
def test_each_page_uses_its_own_width_and_gutter(tmp_path, reverse):
    pages = [page(tmp_path, "normal", 2), page(tmp_path, "wide", 2, scale=2)]
    if reverse:
        pages.reverse()
    doc = extract.load(combine(tmp_path, pages))
    assert doc.columns == 2 and doc.columns_resolved
    names = ["wide", "normal"] if reverse else ["normal", "wide"]
    assert doc.bullets == [f"Built {name} column {column} item {i}"
                           for name in names for column in range(2) for i in range(5)]


@pytest.mark.parametrize("reverse", [False, True])
def test_unresolved_page_cannot_be_hidden_by_single_column_pages(tmp_path, reverse):
    pages = [page(tmp_path, "single", 1), page(tmp_path, "triple", 3)]
    if reverse:
        pages.reverse()
    doc = extract.load(combine(tmp_path, pages))
    assert doc.columns == 3 and not doc.columns_resolved
    assert doc.bullets == []
    by_key = {c.key: c for c in checks.run(doc).checks}
    assert not by_key["bullet_length"].applicable
    assert not by_key["quantified"].applicable
