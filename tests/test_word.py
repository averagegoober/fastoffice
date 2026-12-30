import zipfile

import docx
import fastoffice
import pytest
from lxml import etree
from PIL import Image


def check(path):
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        for n in z.namelist():
            if n.endswith((".xml", ".rels")):
                etree.fromstring(z.read(n))


@pytest.mark.parametrize("stream", [True, False])
def test_word(tmp_path, stream):
    f = tmp_path / "word.docx"
    pic = tmp_path / "image.png"
    Image.new("RGB", (20, 20), "red").save(pic)
    d = fastoffice.Document(streaming=stream)
    d.sections[0].header.add_paragraph("Header")
    d.sections[0].footer.add_paragraph("Footer")
    d.add_style("Test Style", bold=True)
    d.add_heading("Report")
    p = d.add_paragraph("a & b ", "Test Style")
    r = p.add_run("東京 <𝛑>")
    r.bold = r.italic = r.underline = True
    d.add_list(["one", "two"], True)
    d.add_list(["item"])
    if stream:
        with pytest.raises(ReferenceError):
            r.bold = False
    else:
        assert r.bold
    with pytest.raises(ValueError):
        d.add_table([[1], [2, 3]])
    with pytest.raises(ValueError):
        d.add_paragraph("invalid\x00")
    d.add_table([[1, 2], ["<&", 4]])
    d.add_picture(pic)
    d.add_page_break()
    d.add_section().footer.add_paragraph("End")
    d.add_paragraphs(["Last"])
    d.save(f)
    d.save(f)
    check(f)
    out = docx.Document(f)
    assert len(out.sections) == 2
    assert out.sections[0].header.paragraphs[0].text == "Header"
    assert out.sections[1].footer.paragraphs[0].text == "End"
    assert out.paragraphs[1].runs[1].bold
    assert out.paragraphs[1].style.name == "Test Style"
    assert out.tables[0].cell(1, 0).text == "<&"
    assert len(out.inline_shapes) == 1
