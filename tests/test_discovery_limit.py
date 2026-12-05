"""Discovery limits select the strongest candidates across the whole folder."""

import json
from pathlib import Path

import pytest

from resume_radar import cli, discover


def _write(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize("limit", [1, 2, 3, 10])
def test_limit_is_applied_after_confidence_ranking(tmp_path: Path, limit: int):
    weak = _write(tmp_path, "a-resume.txt", "Synthetic note")
    medium = _write(tmp_path, "b-resume.txt", "Education Experience Skills")
    strong = _write(tmp_path, "z/resume.txt",
                    "Education Experience Skills\nsynthetic@example.test")

    found = discover.find(tmp_path, limit=limit)

    assert [c.path for c in found] == [strong, medium, weak][:limit]
    assert [c.confidence for c in found] == [1.0, 0.95, 0.55][:limit]


def test_equal_confidence_keeps_path_order_at_the_limit(tmp_path: Path):
    for name in ["c-resume.txt", "a-resume.txt", "b-resume.txt"]:
        _write(tmp_path, name, "Synthetic note")
    assert [c.path.name for c in discover.find(tmp_path, limit=2)] == [
        "a-resume.txt", "b-resume.txt",
    ]


@pytest.mark.parametrize("limit", [0, -1])
def test_nonpositive_limit_returns_without_extracting(tmp_path: Path, monkeypatch, limit):
    _write(tmp_path, "resume.txt", "Synthetic note")

    def unexpected_extraction(path):
        pytest.fail("a nonpositive limit must not extract any file")

    monkeypatch.setattr(discover, "_score_content", unexpected_extraction)
    assert discover.find(tmp_path, limit=limit) == []


def test_threshold_and_directory_exclusions_still_apply(tmp_path: Path):
    _write(tmp_path, "a-resume.txt", "Synthetic note")
    _write(tmp_path, "node_modules/resume.txt",
           "Education Experience Skills\nsynthetic@example.test")
    wanted = _write(tmp_path, "z-resume.txt", "Education Experience Skills")
    assert [c.path for c in discover.find(tmp_path, limit=1, threshold=0.9)] == [wanted]


def test_scan_json_includes_stronger_candidate_after_default_limit(tmp_path: Path, capsys):
    for i in range(50):
        _write(tmp_path, f"a-resume-{i:02}.txt", "Synthetic note")
    strongest = _write(tmp_path, "z-resume.txt",
                       "Education Experience Skills\nsynthetic@example.test")

    assert cli.main(["scan", str(tmp_path), "--json"]) == 0
    found = json.loads(capsys.readouterr().out)

    assert len(found) == 50
    assert found[0]["path"] == str(strongest)
    assert found[0]["confidence"] == 1.0
    assert [Path(c["path"]).name for c in found[1:]] == [
        f"a-resume-{i:02}.txt" for i in range(49)
    ]
