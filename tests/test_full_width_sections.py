"""Full-width PDF text separates column bands in reading order."""

import json

import pytest

from resume_radar import analyze, cli, extract
from test_resume_radar import write_blocks_pdf


@pytest.mark.parametrize("reverse_input", [False, True])
@pytest.mark.parametrize("pages", [(0,), (0, 2)])
def test_spanning_lines_separate_each_pages_column_bands(reverse_input, pages):
    lines = []
    expected = []
    for page in pages:
        positions = [
            (40, 560, -750, "header"),
            (40, 250, -700, "upper left top"),
            (40, 250, -680, "upper left bottom"),
            (350, 560, -700, "upper right"),
            (40, 560, -640, "middle heading"),
            (40, 560, -620, "middle body"),
            (40, 250, -580, "lower left"),
            (350, 560, -580, "lower right top"),
            (350, 560, -560, "lower right bottom"),
            (40, 560, -520, "footer"),
        ]
        for x0, x1, top, text in positions:
            text = f"page {page} {text}"
            lines.append(extract.Line(page, x0, x1, top, text))
            expected.append(text)
    if reverse_input:
        lines.reverse()

    assert extract.order_columns(lines, 300).splitlines() == expected


def test_middle_section_keeps_a_narrow_continuation_with_its_spanning_bullet():
    lines = [
        extract.Line(0, 40, 250, -700, "- Built 3 upper tools"),
        extract.Line(0, 350, 560, -700, "- Tested 4 upper tools"),
        extract.Line(0, 40, 560, -640, "- Automated a full-width synthetic service"),
        extract.Line(0, 40, 250, -620, "using 5 Python workers"),
        extract.Line(0, 40, 250, -580, "- Deployed 6 lower tools"),
        extract.Line(0, 350, 560, -580, "- Shipped 7 lower tools"),
    ]
    assert extract.collect_bullets(extract.order_columns(lines, 300)) == [
        "Built 3 upper tools", "Tested 4 upper tools",
        "Automated a full-width synthetic service using 5 Python workers",
        "Deployed 6 lower tools", "Shipped 7 lower tools",
    ]


@pytest.fixture
def sectioned_pdf(tmp_path):
    blocks = [(40, 750, ["SYNTHETIC DOCUMENT HEADER " * 3])]
    headers = []
    bullets = []
    for band, y in [("upper", 700), ("lower", 500)]:
        for side, x in [("left", 40), ("right", 340)]:
            header = f"{band} {side}, May 2024 - Jul 2024"
            entry_bullets = [f"Built {band} {side} tool {i}" for i in range(3)]
            blocks.append((x, y, ["EXPERIENCE", header] + [
                f"- {bullet}" for bullet in entry_bullets
            ]))
            headers.append(header)
            bullets.append(entry_bullets)
        if band == "upper":
            header = "Full-width synthetic engineering role, Jan 2025 - Apr 2025"
            bullet = "Automated 5 synthetic Python services across the full-width section"
            blocks += [(40, 600, [header, f"- {bullet}"]),
                       (40, 576, ["using deterministic fixture inputs"])]
            headers.append(header)
            bullets.append([f"{bullet} using deterministic fixture inputs"])
    blocks.append((40, 400, ["SYNTHETIC DOCUMENT FOOTER " * 3]))
    return write_blocks_pdf(tmp_path / "sectioned.pdf", blocks), headers, bullets


@pytest.mark.parametrize("hide_poppler", [False, True])
def test_load_preserves_middle_section_bullets_and_dated_entries(
        sectioned_pdf, monkeypatch, hide_poppler):
    if hide_poppler:
        monkeypatch.setattr(extract.shutil, "which", lambda command: None)
    path, headers, bullets = sectioned_pdf
    doc = extract.load(path)

    assert doc.columns == 2 and doc.columns_resolved
    assert doc.bullets == [bullet for entry in bullets for bullet in entry]
    entries = extract.group_entries(doc.layout_text)
    assert [entry.header for entry in entries] == headers
    assert [entry.bullets for entry in entries] == bullets
    # Reconstruction must neither duplicate nor discard any physical text line.
    lines, _, _ = extract.read_pdf(path)
    assert sorted(doc.layout_text.splitlines()) == sorted(line.text for line in lines)


def test_cli_scores_the_reconstructed_bullets(sectioned_pdf, monkeypatch, capsys):
    monkeypatch.setattr(extract.shutil, "which", lambda command: None)
    path, _, bullets = sectioned_pdf
    expected = analyze(path).to_dict()
    assert expected["bullets"] == sum(len(entry) for entry in bullets)
    length = next(check for check in expected["checks"] if check["key"] == "bullet_length")
    assert length["message"] == "Mean bullet 5.6 words (ceiling 30)"
    assert cli.main(["score", str(path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == expected
