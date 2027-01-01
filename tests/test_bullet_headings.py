"""Standalone section headings must not become bullet text or scoring evidence."""

import json

import pytest

from resume_radar import analyze, cli, extract
from test_resume_radar import write_docx, write_pdf


@pytest.mark.parametrize("heading", [
    "education", "experience", "employment", "work history", "skills",
    "technical skills", "technologies", "projects", "personal projects",
    "pErSoNaL pRoJeCtS", "  technical\t skills  ", "PROJECTS",
])
def test_standard_heading_ends_bullet_and_excludes_following_section_text(heading):
    text = ("- Built 3 parser services\n"
            "    using Python and Docker\n"
            f"{heading}\n"
            "python, docker, sql\n"
            "- Automated 9 release checks\n")

    assert extract.collect_bullets(text) == [
        "Built 3 parser services using Python and Docker",
        "Automated 9 release checks",
    ]


@pytest.mark.parametrize("continuation", [
    "personal projects generated 3 synthetic datasets",
    "skills acquired through 3 parser migrations",
    "using technologies selected for 3 services",
])
def test_heading_words_inside_continuations_are_preserved(continuation):
    text = f"- Built a Python parser\n    {continuation}\n"
    assert extract.collect_bullets(text) == [f"Built a Python parser {continuation}"]


# Exactly 30 words: appending a two-word section heading crosses the scoring limit.
BOUNDARY_BULLET = (
    "Built a Python service that processed 12 synthetic input formats with validation "
    "and repeatable tests across isolated worker processes while preserving source "
    "records for offline analysis and deterministic reporting tasks"
)


@pytest.mark.parametrize("suffix", [".txt", ".docx", ".pdf"])
def test_lowercase_heading_does_not_create_a_length_penalty(
        tmp_path, monkeypatch, capsys, suffix):
    # Exercise the PDF fallback without depending on local Poppler availability.
    monkeypatch.setattr(extract.shutil, "which", lambda command: None)
    assert len(BOUNDARY_BULLET.split()) == 30
    path = tmp_path / f"synthetic{suffix}"
    words = BOUNDARY_BULLET.split()
    lines = ["EXPERIENCE", "- " + " ".join(words[:14]),
             "    " + " ".join(words[14:]), "personal projects"]
    if suffix == ".txt":
        path.write_text("\n".join(lines), encoding="utf-8")
    elif suffix == ".docx":
        write_docx(path, lines)
    else:
        write_pdf(path, lines)

    assert extract.load(path).bullets == [BOUNDARY_BULLET]
    baseline = analyze(path).to_dict()
    by_key = {check["key"]: check for check in baseline["checks"]}
    for key in ("bullet_length", "long_bullets"):
        assert by_key[key]["passed"]
        assert by_key[key]["evidence"] == []

    assert cli.main(["score", str(path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == baseline
