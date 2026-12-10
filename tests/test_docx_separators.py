"""Word's explicit whitespace must survive extraction and downstream scoring."""

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from resume_radar import analyze, extract
from resume_radar.api import app


def docx_bytes(body: str) -> bytes:
    document = (
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body>' + body + '</w:body></w:document>'
    )
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("word/document.xml", document)
    return payload.getvalue()


@pytest.mark.parametrize("separator,expected", [
    ("<w:tab/>", "\t"),
    ("<w:br/>", "\n"),
    ('<w:br w:type="textWrapping"/>', "\n"),
    ("<w:cr/>", "\n"),
])
@pytest.mark.parametrize("split_runs", [False, True])
def test_explicit_separators_preserve_word_boundaries(
        tmp_path: Path, separator: str, expected: str, split_runs: bool):
    if split_runs:
        separator = "</w:r><w:r>" + separator + "</w:r><w:r>"
    path = tmp_path / "resume.docx"
    path.write_bytes(docx_bytes(
        f"<w:p><w:r><w:t>Python</w:t>{separator}<w:t>Docker</w:t></w:r></w:p>"
    ))
    doc = extract.load(path)
    assert doc.text == doc.layout_text == f"Python{expected}Docker"
    assert doc.words == 2


def test_formatting_runs_do_not_insert_word_boundaries(tmp_path: Path):
    path = tmp_path / "resume.docx"
    path.write_bytes(docx_bytes(
        '<w:p><w:r><w:t>Py</w:t></w:r>'
        '<w:r><w:rPr><w:b/></w:rPr><w:t>thon</w:t></w:r>'
        '<w:r><w:t xml:space="preserve"> Docker</w:t></w:r></w:p>'
        '<w:p/><w:p><w:r><w:t>SQL</w:t></w:r></w:p>'
    ))
    assert extract.load(path).text == "Python Docker\nSQL"


@pytest.mark.parametrize("boundary", ["<w:br/>", "<w:cr/>"])
def test_soft_breaks_preserve_bullets_and_scoring(tmp_path: Path, boundary: str):
    lines = [
        "EXPERIENCE",
        "Intern, May 2025 - Aug 2025",
        "- Built 3 Python services",
        "- Automated 9 Docker checks",
        "SKILLS",
        "Python\tDocker",
    ]
    xml_text = boundary.join(f"<w:t>{line}</w:t>" for line in lines[:-1])
    body = (f"<w:p><w:r>{xml_text}{boundary}<w:t>Python</w:t>"
            "<w:tab/><w:t>Docker</w:t></w:r></w:p>")
    path = tmp_path / "resume.docx"
    path.write_bytes(docx_bytes(body))
    reference = tmp_path / "reference.docx"
    reference.write_bytes(docx_bytes("".join(
        f'<w:p><w:r><w:t xml:space="preserve">{line}</w:t></w:r></w:p>'
        for line in lines
    )))

    doc = extract.load(path)
    assert doc.text == "\n".join(lines)
    assert doc.bullets == ["Built 3 Python services", "Automated 9 Docker checks"]
    assert extract.group_entries(doc.layout_text) == extract.group_entries(
        extract.load(reference).layout_text)
    actual = analyze(path, "Python Docker").to_dict()
    expected = analyze(reference, "Python Docker").to_dict()
    actual.pop("resume")
    expected.pop("resume")
    assert actual == expected

    with TestClient(app) as client:
        response = client.post("/score", files={"file": (path.name, path.read_bytes())},
                               data={"job_description": "Python Docker"})
    assert response.status_code == 200
    assert response.json() == {"resume": path.name, **expected}
