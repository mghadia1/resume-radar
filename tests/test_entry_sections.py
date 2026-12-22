"""Undated sections must not borrow the preceding entry's dates or tense."""

import json

import pytest

from resume_radar import analyze, checks, cli, extract
from test_resume_radar import write_docx, write_pdf


@pytest.mark.parametrize("heading", [
    "EDUCATION", "EXPERIENCE", "Employment", "Work History", "SKILLS",
    "Technical Skills", "Technologies", "PROJECTS", "Personal Projects",
    "  personal\t projects  ",
])
def test_standard_section_heading_ends_the_active_dated_entry(heading):
    layout = "\n".join([
        "Intern, May 2025 - Aug 2025",
        "- Built 3 Python services",
        heading,
        "- Maintain 2 synthetic tools",
    ])
    entry, = extract.group_entries(layout)

    assert entry.lines == ["- Built 3 Python services"]
    assert entry.bullets == ["Built 3 Python services"]
    assert checks.tense_problems([entry]) == []


def test_a_dated_entry_after_a_section_starts_its_own_block():
    layout = "\n".join([
        "Intern, May 2025 - Aug 2025",
        "- Built 3 Python services",
        "PROJECTS",
        "- Maintain 2 undated tools",
        "Parser, Sep 2025 - Present",
        "- Maintain 4 parser fixtures",
    ])
    entries = extract.group_entries(layout)
    assert [e.current for e in entries] == [False, True]
    assert [e.bullets for e in entries] == [
        ["Built 3 Python services"], ["Maintain 4 parser fixtures"],
    ]
    assert checks.tense_problems(entries) == []


def test_heading_words_inside_content_do_not_end_an_entry():
    layout = "\n".join([
        "Intern, May 2025 - Aug 2025",
        "- Built 3 projects",
        "using technical skills from coursework",
        "SYNTHETIC TEAM",
        "- Maintain 2 services",
    ])
    entry, = extract.group_entries(layout)
    assert entry.bullets == [
        "Built 3 projects using technical skills from coursework", "Maintain 2 services",
    ]
    assert checks.tense_problems([entry]) == [
        "Intern, May 2025 - Aug 2025: mixes past and present tense",
    ]


@pytest.mark.parametrize("bullets,problem", [
    (["Maintain 2 services"], "past role written in the present tense"),
    (["Built 3 services", "Maintain 2 services"], "mixes past and present tense"),
])
def test_a_section_boundary_does_not_hide_a_real_tense_problem(bullets, problem):
    header = "Intern, May 2025 - Aug 2025"
    layout = "\n".join([
        header, *(f"- {b}" for b in bullets),
        "PROJECTS", "- Built 4 synthetic tools",
    ])
    entries = extract.group_entries(layout)
    assert entries[0].bullets == bullets
    assert checks.tense_problems(entries) == [f"{header}: {problem}"]


@pytest.mark.parametrize("suffix", [".txt", ".docx", ".pdf"])
@pytest.mark.parametrize("dated_bullet", [False, True])
def test_scoring_and_cli_do_not_penalize_undated_project_tense(
        tmp_path, monkeypatch, capsys, suffix, dated_bullet):
    # Use the deterministic PDF fallback on every host.
    monkeypatch.setattr(extract.shutil, "which", lambda command: None)
    lines = ["EXPERIENCE", "Intern, May 2025 - Aug 2025"]
    if dated_bullet:
        lines.append("- Built 3 Python services")
    lines += ["PROJECTS", "- Maintain 2 synthetic tools"]
    path = tmp_path / f"synthetic{suffix}"
    if suffix == ".pdf":
        write_pdf(path, lines)
    elif suffix == ".docx":
        write_docx(path, lines)
    else:
        path.write_text("\n".join(lines), encoding="utf-8")

    result = analyze(path).to_dict()
    tense = next(c for c in result["checks"] if c["key"] == "tense_consistency")
    assert tense["passed"]
    assert tense["evidence"] == []
    assert tense["applicable"] is dated_bullet
    assert tense["points"] == tense["max_points"] == (4 if dated_bullet else 0)
    assert result["bullets"] == 1 + dated_bullet

    assert cli.main(["score", str(path), "--json"]) == 0
    output = capsys.readouterr()
    assert output.err == ""
    assert json.loads(output.out) == result
