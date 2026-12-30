import struct
import zipfile

import docx
import fastoffice
import pytest
from test_word import check


def raw(path):
    data = path.read_bytes()
    with zipfile.ZipFile(path) as z:
        out = {}
        for e in z.infolist():
            a = (
                e.header_offset
                + 30
                + sum(struct.unpack_from("<HH", data, e.header_offset + 26))
            )
            out[e.filename] = data[a : a + e.compress_size]
        return out


def test_fill(tmp_path):
    path = tmp_path / "input.docx"
    out = tmp_path / "filled.docx"
    obj = docx.Document()
    p = obj.add_paragraph()
    p.add_run("Hi {{na").bold = True
    p.add_run("me}}. {{name}}!").italic = True
    obj.sections[0].header.paragraphs[0].text = "{{name}}"
    obj.sections[0].footer.paragraphs[0].text = "{{name}}"
    obj.add_table(1, 1).cell(0, 0).text = "{{name}}"
    obj.save(path)
    tpl = fastoffice.Template.open(path)
    tpl.render({"name": "A & <B>"}).save(out)
    check(out)
    d = docx.Document(out)
    assert d.paragraphs[0].text == "Hi A & <B>. A & <B>!"
    assert d.paragraphs[0].runs[0].bold and d.paragraphs[0].runs[1].italic
    assert (
        d.sections[0].header.paragraphs[0].text
        == d.sections[0].footer.paragraphs[0].text
        == d.tables[0].cell(0, 0).text
        == "A & <B>"
    )
    a, b = raw(path), raw(out)
    assert a.keys() == b.keys()
    assert {k for k in a if a[k] != b[k]} == {
        "word/document.xml",
        "word/header1.xml",
        "word/footer1.xml",
    }
    with pytest.raises(KeyError):
        tpl.render({}).save(out)
    assert raw(out) == b
    tpl.render_many([{"name": i} for i in range(2)], tmp_path, "{name}.docx")
    assert docx.Document(tmp_path / "1.docx").paragraphs[0].text == "Hi 1. 1!"
    with pytest.raises(ValueError):
        fastoffice.Template.open(path, max_bytes=50000)


def test_bad(tmp_path):
    p = tmp_path / "bad.docx"
    for name, s in [
        ("../bad", ""),
        ("a.xml", "<!DOCTYPE a><a/>"),
        ("b.xml", "<p>" * 200),
        ("bomb", "A" * 200000),
    ]:
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(name, s)
            for f in ["[Content_Types].xml", "_rels/.rels", "word/document.xml"]:
                z.writestr(f, "<p/>")
        with pytest.raises(ValueError):
            fastoffice.Template.open(p, 100000)
