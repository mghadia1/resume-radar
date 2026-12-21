"""Optional model transport failures must preserve deterministic scoring."""

import http.client
import io
import json
import ssl
import urllib.error
from unittest.mock import Mock

import pytest

from resume_radar import analyze, cli, suggest
from test_watch import RESUME


PRIVATE = "synthetic-private-key-and-resume-text"
ERRORS = [
    pytest.param(lambda: urllib.error.URLError(PRIVATE), id="url-error"),
    pytest.param(lambda: urllib.error.HTTPError(
        "https://example.invalid/" + PRIVATE, 503, PRIVATE, {}, None
    ), id="http-error"),
    pytest.param(lambda: TimeoutError(PRIVATE), id="timeout"),
    pytest.param(lambda: ConnectionResetError(PRIVATE), id="reset"),
    pytest.param(lambda: ssl.SSLError(PRIVATE), id="tls"),
    pytest.param(lambda: http.client.RemoteDisconnected(PRIVATE), id="disconnect"),
    pytest.param(lambda: http.client.BadStatusLine(PRIVATE), id="bad-status"),
    pytest.param(lambda: http.client.IncompleteRead(PRIVATE.encode(), 999), id="truncated"),
]


def fail_request(monkeypatch, failure, stage):
    response = io.BytesIO()
    if stage == "open":
        urlopen = Mock(side_effect=failure)
    else:
        response.read = Mock(side_effect=failure)
        urlopen = Mock(return_value=response)
    monkeypatch.setattr(suggest.urllib.request, "urlopen", urlopen)
    return urlopen, response


@pytest.mark.parametrize("error_factory", ERRORS)
@pytest.mark.parametrize("stage", ["open", "read"])
def test_transport_failure_is_unavailable_without_private_details(
        monkeypatch, error_factory, stage):
    failure = error_factory()
    urlopen, response = fail_request(monkeypatch, failure, stage)

    with pytest.raises(suggest.SuggestionUnavailable) as caught:
        suggest.rewrite([PRIVATE], api_key="synthetic-key", timeout=7)

    assert str(caught.value) == f"model request failed ({type(failure).__name__})"
    assert PRIVATE not in str(caught.value)
    assert caught.value.__cause__ is failure
    assert urlopen.call_count == 1  # No implicit retry or duplicate model charge.
    assert urlopen.call_args.kwargs == {"timeout": 7}
    if stage == "read":
        assert response.closed


@pytest.mark.parametrize("stage", ["open", "read"])
@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_score_survives_model_disconnect(
        tmp_path, monkeypatch, capsys, stage, as_json):
    path = tmp_path / "synthetic-resume.txt"
    path.write_text(RESUME, encoding="utf-8")
    baseline = analyze(path).to_dict()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic-key")
    fail_request(monkeypatch, http.client.RemoteDisconnected(PRIVATE), stage)

    argv = ["score", str(path), "--suggest"] + (["--json"] if as_json else [])
    assert cli.main(argv) == 0
    output = capsys.readouterr()
    assert output.err == ""
    assert PRIVATE not in output.out
    error = "model request failed (RemoteDisconnected)"
    if as_json:
        result = json.loads(output.out)
        assert result.pop("suggestions") == []
        assert result.pop("suggestions_error") == error
        assert result == baseline
    else:
        assert f"{baseline['percent']:.1f}%" in output.out
        assert "[PASS]" in output.out
        assert f"(suggestions off: {error})" in output.out


@pytest.mark.parametrize("stage", ["open", "read"])
def test_programming_errors_are_not_hidden(monkeypatch, stage):
    failure = TypeError("synthetic programming error")
    fail_request(monkeypatch, failure, stage)
    with pytest.raises(TypeError) as caught:
        suggest.rewrite(["Built a synthetic parser"], api_key="synthetic-key")
    assert caught.value is failure
