"""Model-provided originals must come verbatim from the submitted subset.

All bullets and replies are synthetic. HTTP is mocked throughout.
"""

import io
import json

import pytest

from resume_radar import analyze, cli, suggest


SUBMITTED = "Built a synthetic parser in C++ for 12 formats."


def _entry(original=SUBMITTED, suggested="Built a C++ parser for 12 formats."):
    return {"original": original, "suggested": suggested, "why": "Tighter wording."}


def _mock_reply(monkeypatch, entries):
    payload = json.dumps({"content": [{"text": json.dumps({"rewrites": entries})}]}).encode()
    requests = []

    def urlopen(request, timeout):
        requests.append(json.loads(request.data))
        return io.BytesIO(payload)

    monkeypatch.setattr(suggest.urllib.request, "urlopen", urlopen)
    return requests


@pytest.mark.parametrize("original", [
    "Unsubmitted synthetic bullet",
    "Built a synthetic parser",  # truncated echo
    SUBMITTED + " Added an unsupported claim.",
    SUBMITTED.lower(),
    " " + SUBMITTED,
    SUBMITTED + "\n",
    SUBMITTED.replace("synthetic parser", "synthetic  parser"),
    SUBMITTED.replace("C++", "C#"),
    "",
    None,
    12,
    [SUBMITTED],
    {"text": SUBMITTED},
])
def test_rewrite_drops_originals_not_exactly_submitted(monkeypatch, original):
    _mock_reply(monkeypatch, [_entry(original)])
    assert suggest.rewrite([SUBMITTED], api_key="synthetic-key") == []


def test_rewrite_drops_a_missing_original(monkeypatch):
    _mock_reply(monkeypatch, [{"suggested": "Built an unrelated parser."}])
    assert suggest.rewrite([SUBMITTED], api_key="synthetic-key") == []


@pytest.mark.parametrize("bullet", [
    SUBMITTED,
    "Parsed café data with Python — 12 synthetic records.",
    "Built a parser\nfor synthetic data.",
    "  Built a synthetic parser.  ",
])
def test_exact_originals_and_suggestion_text_are_preserved(monkeypatch, bullet):
    entry = _entry(bullet, suggested="  Model wording is preserved.\n")
    entry["why"] = "  Explanation.\n"
    requests = _mock_reply(monkeypatch, [entry])
    assert [s.to_dict() for s in suggest.rewrite([bullet], api_key="synthetic-key")] == [entry]
    assert bullet in requests[0]["messages"][0]["content"]


def test_mixed_reply_keeps_valid_siblings_in_response_order(monkeypatch):
    other = "Automated 4 synthetic checks."
    entries = [_entry("Unknown original"), _entry(other), _entry(), _entry("Wrong source")]
    _mock_reply(monkeypatch, entries)
    out = suggest.rewrite([SUBMITTED, other], api_key="synthetic-key")
    assert [s.to_dict() for s in out] == entries[1:3]


@pytest.mark.parametrize("valid_sibling", [False, True])
def test_analysis_filters_against_submitted_subset_not_whole_resume(
        monkeypatch, tmp_path, valid_sibling):
    bullets = [f"Built synthetic parser number {i}." for i in range(7)]
    path = tmp_path / "synthetic.txt"
    path.write_text("PROJECTS\n" + "\n".join(f"- {b}" for b in bullets), encoding="utf-8")
    baseline = analyze(path).to_dict()
    entries = [_entry(bullets[-1]), _entry("Unsubmitted synthetic bullet")]
    if valid_sibling:
        entries.append(_entry(bullets[0]))
    requests = _mock_reply(monkeypatch, entries)
    result = analyze(path, with_suggestions=True, api_key="synthetic-key").to_dict()
    assert result.pop("suggestions", []) == ([entries[-1]] if valid_sibling else [])
    assert result == baseline
    prompt = requests[0]["messages"][0]["content"]
    assert bullets[0] in prompt and bullets[-1] not in prompt


@pytest.mark.parametrize("json_output", [False, True])
def test_cli_does_not_surface_unsubmitted_originals(monkeypatch, tmp_path, capsys, json_output):
    path = tmp_path / "synthetic.txt"
    path.write_text(f"PROJECTS\n- {SUBMITTED}\n", encoding="utf-8")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-key")
    foreign = _entry("Unsubmitted synthetic bullet", "Unsupported synthetic claim.")
    _mock_reply(monkeypatch, [foreign, _entry()])
    argv = ["score", str(path), "--suggest"] + (["--json"] if json_output else [])
    assert cli.main(argv) == 0
    output = capsys.readouterr()
    assert not output.err
    assert foreign["original"] not in output.out
    assert foreign["suggested"] not in output.out
    if json_output:
        assert json.loads(output.out)["suggestions"] == [_entry()]
    else:
        assert "REWRITE" in output.out
        assert _entry()["suggested"] in output.out
