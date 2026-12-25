"""Layout whitespace must not change known phrases or their scoring weight."""

import json

import pytest
from fastapi.testclient import TestClient

from resume_radar import analyze, cli, extract, keywords
from resume_radar.api import app
from test_resume_radar import write_docx, write_pdf


GAPS = ["  ", "\t\t", "\r\n    ", "\u00a0\u00a0"]


@pytest.mark.parametrize("phrase", [
    "machine learning", "natural language processing", "unit testing",
])
@pytest.mark.parametrize("gap", GAPS)
def test_known_phrases_survive_layout_whitespace(phrase, gap):
    varied = phrase.upper().replace(" ", gap)
    assert keywords.tokenize(f"({varied}), {phrase}.") == {phrase}


@pytest.mark.parametrize("side", ["resume", "jd", "both"])
@pytest.mark.parametrize("gap", GAPS)
def test_whitespace_preserves_full_keyword_report(side, gap):
    resume = "Software Engineer; machine learning; unit testing; Python."
    jd = "Software Engineer\nmachine learning; unit testing; unit testing; Docker."
    expected = keywords.compare(resume, jd).to_dict()
    assert expected["hard_matched"] == ["machine learning", "unit testing"]
    assert expected["hard_missing"] == ["docker"]
    assert expected["emphasis"] == {"unit testing": 2}

    def vary(text):
        return text.replace("machine learning", f"machine{gap}learning").replace(
            "unit testing", f"unit{gap}testing")

    actual = keywords.compare(
        vary(resume) if side in {"resume", "both"} else resume,
        vary(jd) if side in {"jd", "both"} else jd,
    )
    assert actual.to_dict() == expected


def test_mixed_spacing_combines_emphasis_under_the_canonical_phrase():
    jd = ("Software Engineer\nunit testing; unit  testing; UNIT\r\nTESTING; "
          "unit test; machine\t\tlearning; machine learning; Python.")
    match = keywords.compare("Software Engineer Python", jd)
    assert match.hard_missing == ["machine learning", "unit testing"]
    assert match.emphasis == {"unit testing": 3, "machine learning": 2}
    assert match.priority == ["unit testing", "machine learning"]
    assert "unit test" in match.missing
    assert "unit" not in match.missing and "testing" not in match.missing


@pytest.mark.parametrize("text", [
    "machine  learningcurve", "premachine\t\tlearning",
    "machine, learning", "machine;;learning", "machine_learning",
])
def test_whitespace_normalization_keeps_word_and_punctuation_boundaries(text):
    assert "machine learning" not in keywords.tokenize(text)


@pytest.mark.parametrize("suffix", ["txt", "docx", "pdf"])
def test_analysis_cli_and_api_agree_on_whitespace_phrases(
        tmp_path, monkeypatch, capsys, suffix):
    # Force the portable PDF fallback; no model or board requests are needed.
    monkeypatch.setattr(extract.shutil, "which", lambda command: None)
    lines = ["Software Engineer", "SKILLS", "machine  learning; unit  testing."]
    path = tmp_path / f"synthetic.{suffix}"
    if suffix == "pdf":
        write_pdf(path, lines)
    elif suffix == "docx":
        write_docx(path, lines)
    else:
        path.write_text("\n".join(lines), encoding="utf-8")
    jd = "Software Engineer\nmachine\r\n    learning; unit\t\ttesting."
    expected = keywords.compare(
        "Software Engineer; machine learning; unit testing.",
        "Software Engineer\nmachine learning; unit testing.",
    ).to_dict()
    assert expected["percent"] == 100.0
    assert analyze(path, jd).to_dict()["keywords"] == expected

    jd_path = tmp_path / "jd.txt"
    jd_path.write_text(jd, encoding="utf-8")
    assert cli.main(["score", str(path), "--jd", str(jd_path), "--json"]) == 0
    output = capsys.readouterr()
    assert output.err == ""
    assert json.loads(output.out)["keywords"] == expected

    with TestClient(app) as client:
        response = client.post("/score", files={"file": (path.name, path.read_bytes())},
                               data={"job_description": jd})
    assert response.status_code == 200
    assert response.json()["keywords"] == expected
