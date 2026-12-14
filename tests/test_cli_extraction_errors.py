"""Expected resume extraction failures should be actionable CLI errors."""

import os
from pathlib import Path
import subprocess
import sys

import pytest
from pypdf import PdfWriter

from resume_radar import cli
from test_resume_radar import GOOD_LINES, write_pdf


@pytest.fixture(params=['missing', 'blank', 'malformed_pdf', 'protected_pdf'])
def unreadable_resume(request, tmp_path):
    path = tmp_path / 'unreadable.pdf'
    if request.param == 'blank':
        path = tmp_path / 'blank.txt'
        path.write_text('  \n', encoding='utf-8')
    elif request.param == 'malformed_pdf':
        path.write_bytes(b'not a PDF')
    elif request.param == 'protected_pdf':
        source = write_pdf(tmp_path / 'source.pdf', GOOD_LINES)
        writer = PdfWriter(clone_from=source)
        writer.encrypt('synthetic-test-password')
        writer.write(path)
        writer.close()
    return path


@pytest.mark.parametrize('as_json', [False, True])
def test_score_reports_extraction_errors_without_partial_output(
        unreadable_resume, tmp_path, capsys, as_json):
    log = tmp_path / 'runs.csv'
    argv = ['score', str(unreadable_resume), '--log', str(log)]
    if as_json:
        argv.append('--json')
    assert cli.main(argv) == 1
    output = capsys.readouterr()
    assert output.out == ''
    assert output.err.startswith('error: ')
    assert unreadable_resume.name in output.err
    assert 'Traceback' not in output.err
    assert not log.exists()


@pytest.mark.parametrize('bad_side', ['left', 'right'])
def test_compare_reports_extraction_failure_on_either_side(
        tmp_path, capsys, bad_side):
    good = tmp_path / 'good.txt'
    good.write_text('\n'.join(GOOD_LINES), encoding='utf-8')
    bad = tmp_path / 'missing.pdf'
    left, right = (bad, good) if bad_side == 'left' else (good, bad)
    assert cli.main(['compare', str(left), str(right), '--json']) == 1
    output = capsys.readouterr()
    assert output.out == ''
    assert output.err == f'error: no such file: {bad}\n'


def test_module_entrypoint_exits_one_without_a_traceback(tmp_path):
    missing = tmp_path / 'missing.pdf'
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1] / 'src'))
    result = subprocess.run(
        [sys.executable, '-m', 'resume_radar.cli', 'score', str(missing)],
        capture_output=True, text=True, env=env, check=False,
    )
    assert result.returncode == 1
    assert result.stdout == ''
    assert result.stderr == f'error: no such file: {missing}\n'


def test_unexpected_scoring_errors_still_propagate(monkeypatch, tmp_path):
    def broken(*args, **kwargs):
        raise RuntimeError('unexpected scoring defect')

    monkeypatch.setattr(cli, 'analyze', broken)
    with pytest.raises(RuntimeError, match='unexpected scoring defect'):
        cli.main(['score', str(tmp_path / 'resume.txt')])
