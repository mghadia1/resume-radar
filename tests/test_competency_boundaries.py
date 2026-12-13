"""Competency phrases must not turn longer words into candidate evidence."""

import pytest

from resume_radar import analyze, competencies


@pytest.mark.parametrize("bullet,name,term", [
    ("Implemented a code reviewer for Python repositories", "teamwork", "code review"),
    ("Investigated cross-functionality in a Python module", "teamwork", "cross-functional"),
    ("Produced a write-updater for release notes", "communication", "write-up"),
    ("Migrated 3 buffers from scratchpad memory", "initiative", "from scratch"),
    ("Measured steam offload rates at 3 terminals", "teamwork", "team of"),
])
def test_longer_words_do_not_evidence_a_competency(bullet, name, term):
    report = competencies.assess([bullet])
    detail = next(c for c in report.coverage if c.name == name)

    assert term not in detail.terms
    assert detail.bullets == []
    assert not detail.covered


@pytest.mark.parametrize("bullet,name,term", [
    ("Participated in code review for the parser", "teamwork", "code review"),
    ("Joined a cross-functional team for delivery", "teamwork", "cross-functional"),
    ("Prepared a write-up for the migration", "communication", "write-up"),
    ("Implemented the parser from scratch", "initiative", "from scratch"),
    ("Diagnosed the root cause of 3 failures", "analytical", "root cause"),
    ("Completed a self-directed migration", "initiative", "self-directed"),
])
def test_complete_phrases_still_evidence_a_competency(bullet, name, term):
    report = competencies.assess([bullet])
    detail = next(c for c in report.coverage if c.name == name)

    assert term in detail.terms
    assert detail.bullets == [bullet]
    assert detail.covered


@pytest.mark.parametrize("term", ["code review", "cross-functional", "write-up"])
def test_phrase_boundaries_accept_punctuation_and_case(term):
    bullet = f"Recorded ({term.upper()}), observations."
    report = competencies.assess([bullet])
    assert any(term in c.terms and c.bullets == [bullet] for c in report.coverage)


@pytest.mark.parametrize("bullet,name,term", [
    ("Participated in code reviews for the parser", "teamwork", "code review"),
    ("Participated in peer reviews for the parser", "teamwork", "peer review"),
    ("Worked with the teams on delivery", "teamwork", "with the team"),
    ("Prepared write-ups for the migration", "communication", "write-up"),
    ("Identified root causes of 3 failures", "analytical", "root cause"),
])
def test_common_phrase_plurals_keep_their_canonical_evidence(bullet, name, term):
    report = competencies.assess([bullet])
    detail = next(c for c in report.coverage if c.name == name)
    assert term in detail.terms
    assert detail.bullets == [bullet]
    assert detail.covered


def test_analysis_does_not_claim_teamwork_from_a_tool_name(tmp_path):
    resume = tmp_path / "resume.txt"
    resume.write_text(
        "PROJECTS\n- Implemented a code reviewer for Python repositories\n",
        encoding="utf-8",
    )

    payload = analyze(resume).to_dict()["competencies"]
    teamwork = next(d for d in payload["detail"] if d["name"] == "teamwork")
    assert "teamwork" not in payload["covered"]
    assert "teamwork" in payload["undetectable"]
    assert teamwork == {
        "name": "teamwork", "status": "not_detectable", "covered": False,
        "count": 0, "terms": [], "example": "",
    }
