"""Malformed optional API responses must not discard deterministic scoring."""

import io
import json
from unittest import mock

import pytest

from resume_radar import analyze, cli, suggest
from test_watch import RESUME


def encoded(value):
    return json.dumps(value).encode()


BAD_RESPONSES = [
    pytest.param(b'private-response-not-json', id="invalid-json"),
    pytest.param(b'{"private-response":', id="truncated-json"),
    pytest.param(b'\xffprivate-response', id="invalid-encoding"),
    pytest.param(encoded(None), id="null-payload"),
    pytest.param(encoded([]), id="array-payload"),
    pytest.param(encoded("private-response"), id="string-payload"),
    pytest.param(encoded({"error": "private-response"}), id="missing-content"),
    pytest.param(encoded({"content": None}), id="null-content"),
    pytest.param(encoded({"content": "private-response"}), id="string-content"),
    pytest.param(encoded({"content": {}}), id="object-content"),
    pytest.param(encoded({"content": [None]}), id="null-block"),
    pytest.param(encoded({"content": ["private-response"]}), id="string-block"),
    pytest.param(encoded({"content": [{"text": None}]}), id="null-text"),
    pytest.param(encoded({"content": [{"text": ["private-response"]}]}), id="array-text"),
    pytest.param(encoded({"content": [{"text": 7}]}), id="numeric-text"),
]


@pytest.mark.parametrize("raw", BAD_RESPONSES)
def test_malformed_response_is_unavailable_with_safe_diagnostics(raw):
    response = io.BytesIO(raw)
    with mock.patch.object(suggest.urllib.request, "urlopen", return_value=response) as opened:
        with pytest.raises(suggest.SuggestionUnavailable) as error:
            suggest.rewrite(["Built a synthetic parser"], api_key="synthetic-key")
    assert "model response" in str(error.value)
    assert "private-response" not in str(error.value)
    assert "synthetic-key" not in str(error.value)
    opened.assert_called_once()
    assert response.closed


@pytest.mark.parametrize("payload", [
    {"content": []},
    {"content": [{"type": "tool_use", "input": {"text": "not a rewrite"}}]},
    {"content": [{"text": ""}]},
])
def test_valid_empty_or_nontext_content_returns_no_suggestions(payload):
    with mock.patch.object(suggest.urllib.request, "urlopen",
                           return_value=io.BytesIO(encoded(payload))):
        assert suggest.rewrite(["Built a synthetic parser"], api_key="synthetic-key") == []


def test_text_blocks_still_concatenate_in_order_with_unicode():
    payload = {"content": [
        {"type": "tool_use", "input": {}},
        {"type": "text", "text": '{"rewrites":[{"original":"Built a parser",'},
        {"type": "text", "text": '"suggested":"Built a café parser","why":"clarity"}]}'},
    ]}
    with mock.patch.object(suggest.urllib.request, "urlopen",
                           return_value=io.BytesIO(encoded(payload))):
        result = suggest.rewrite(["Built a parser"], api_key="synthetic-key")
    assert [item.to_dict() for item in result] == [
        {"original": "Built a parser", "suggested": "Built a café parser", "why": "clarity"}
    ]


@pytest.mark.parametrize("raw", [b'private-response-not-json',
                                encoded({"content": [{"text": None}]})])
@pytest.mark.parametrize("as_json", [False, True])
def test_score_cli_preserves_report_when_response_is_malformed(
        tmp_path, monkeypatch, capsys, raw, as_json):
    resume = tmp_path / "synthetic.txt"
    resume.write_text(RESUME, encoding="utf-8")
    baseline = analyze(resume).to_dict()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-key")
    args = ["score", str(resume), "--suggest"] + (["--json"] if as_json else [])
    with mock.patch.object(suggest.urllib.request, "urlopen",
                           return_value=io.BytesIO(raw)):
        assert cli.main(args) == 0
    output = capsys.readouterr()
    assert output.err == ""
    assert "private-response" not in output.out
    if as_json:
        result = json.loads(output.out)
        assert result.pop("suggestions") == []
        assert "model response" in result.pop("suggestions_error")
        assert result == baseline
    else:
        assert f"{baseline['percent']}%  ({baseline['score']}/{baseline['max_score']} points)" in output.out
        assert "suggestions off:" in output.out


def test_rewrite_parser_programming_errors_are_not_silenced():
    payload = encoded({"content": [{"text": "{}"}]})
    with mock.patch.object(suggest.urllib.request, "urlopen", return_value=io.BytesIO(payload)), \
         mock.patch.object(suggest, "parse_rewrites", side_effect=TypeError("internal bug")):
        with pytest.raises(TypeError, match="internal bug"):
            suggest.rewrite(["Built a parser"], api_key="synthetic-key")
