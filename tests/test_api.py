from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import fastoffice
import pytest
from docx import Document


@pytest.mark.parametrize("level", [0, 1, 9])
def test_compression(level, tmp_path):
    dest = tmp_path / "output.docx"
    with fastoffice.Document(compression=level, streaming=True) as d:
        d.add_paragraphs(str(i) for i in range(1030))
        d.add_table([i, "hello"] for i in range(2000))
        d.save(dest)
    with ZipFile(dest) as z:
        assert z.getinfo("word/document.xml").compress_type == (
            ZIP_DEFLATED if level else ZIP_STORED
        )
    doc = Document(dest)
    assert len(doc.paragraphs) == 1030
    assert len(doc.tables[0].rows) == 2000


def test_errors(tmp_path):
    with pytest.raises(ValueError):
        fastoffice.Document(compression=10)
    d = fastoffice.Document()
    with pytest.raises(ValueError):
        d.add_heading("heading", 10)
    with pytest.raises(ValueError):
        d.add_table([])
    with pytest.raises(TypeError):
        d.add_paragraphs([42])
    with pytest.raises(FileNotFoundError):
        d.add_picture(tmp_path / "missing.png")
    s = fastoffice.Presentation().slides.add_slide(
        fastoffice.Presentation().slide_layouts[6]
    )
    with pytest.raises(ValueError):
        s.shapes.add_textbox(0, 0, 0, 1)
    with pytest.raises(ValueError):
        s.shapes.add_table([[1], [2, 3]], 0, 0, 100, 100)
    bad = tmp_path / "not.zip"
    bad.write_bytes(b"garbage")
    with pytest.raises(ValueError):
        fastoffice.Template.open(bad)


def test_spill(tmp_path):
    template = tmp_path / "large.docx"
    out = tmp_path / "large-filled.docx"
    d = fastoffice.Document()
    d.add_paragraph("{{name}}")
    d.add_paragraphs("y" * 200 for _ in range(6000))
    d.save(template)
    fastoffice.Template.open(template).render({"name": "ok"}).save(out, compression=0)
    assert out.stat().st_size > 1048576
    assert Document(out).paragraphs[0].text == "ok"
