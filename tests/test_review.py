from zipfile import ZipFile

import docx
import pptx
import pytest
from fastoffice import Document, Presentation, Template
from fastoffice.shared import Inches
from PIL import Image
from test_word import check


@pytest.mark.parametrize("stream", [True, False])
def test_table_rollback_and_line_breaks(tmp_path, stream):
    d = Document(streaming=stream)
    d.add_paragraph("Keep")

    def fail():
        for _ in range(3000):
            yield ["first", "second"]
        raise RuntimeError("generator failed")

    with pytest.raises(RuntimeError, match="generator failed"):
        d.add_table(fail())
    d.add_table([["left\tright\r\nnext & last"]])
    path = tmp_path / "rollback.docx"
    d.save(path)
    saved = docx.Document(path)
    assert saved.paragraphs[0].text == "Keep"
    assert len(saved.tables) == 1
    assert saved.tables[0].cell(0, 0).text == "left\tright\nnext & last"


def test_word_image_reuse(tmp_path):
    img = tmp_path / "pic.png"
    Image.new("RGB", (40, 40), "blue").save(img)
    d = Document()
    d.add_picture(img)
    d.add_picture(img, width=Inches(2))
    dest = tmp_path / "repeated.docx"
    d.save(dest)
    check(dest)
    with ZipFile(dest) as z:
        assert [k for k in z.namelist() if k.startswith("word/media/")] == [
            "word/media/image1.png"
        ]
    out = docx.Document(dest)
    assert len(out.inline_shapes) == 2
    assert out.inline_shapes[1].width == Inches(2)


def test_spool_and_image_reuse(tmp_path):
    img = tmp_path / "pic.png"
    Image.new("RGB", (40, 40), "blue").save(img)
    deck = Presentation(streaming=True, compression=0)
    first = deck.slides.add_slide(deck.slide_layouts[6])
    first.shapes.add_picture(img, 0, 0)
    first.shapes.add_picture(img, Inches(1), 0)
    for i in range(60):
        s = deck.slides.add_slide(deck.slide_layouts[6])
        s.shapes.add_textbox(0, 0, Inches(5), Inches(5)).text = str(i) + "x" * 20000
    with pytest.raises(ReferenceError):
        first.shapes.add_textbox(0, 0, 1, 1)
    last = deck.slides.add_slide(deck.slide_layouts[6])
    last.shapes.add_picture(img, 0, 0)
    f = tmp_path / "spill.pptx"
    deck.save(f)
    deck.save(f)
    assert f.stat().st_size > 1048576
    check(f)
    with ZipFile(f) as z:
        assert len([k for k in z.namelist() if k.startswith("ppt/media/")]) == 1
    p = pptx.Presentation(f)
    assert p.slides[-1].shapes[0].image.blob == img.read_bytes()
    assert p.slides[58].shapes[0].text == "57" + "x" * 20000


def test_unchanged_exact(tmp_path):
    d = Document()
    d.add_paragraph("No fields here")
    src = tmp_path / "plain.docx"
    dest = tmp_path / "copy.docx"
    d.save(src)
    Template.open(src).render({}).save(dest)
    assert src.read_bytes() == dest.read_bytes()


@pytest.mark.parametrize("bad", ["", "<e/><e/>", "text<a/>", "<p/>trailing"])
def test_invalid_xml(tmp_path, bad):
    f = tmp_path / "bad.docx"
    with ZipFile(f, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("_rels/.rels", "<Relationships/>")
        z.writestr("word/document.xml", bad)
    with pytest.raises(ValueError):
        Template.open(f)


def test_atomic_failure(tmp_path):
    pic = tmp_path / "missing.png"
    Image.new("RGB", (5, 5)).save(pic)
    d = Document()
    d.add_picture(pic)
    pic.rename(tmp_path / "moved.png")
    dest = tmp_path / "original.docx"
    dest.write_bytes(b"old")
    with pytest.raises(FileNotFoundError):
        d.save(dest)
    assert dest.read_bytes() == b"old"


@pytest.mark.parametrize("ext", ["docx", "pptx"])
def test_parallel_templates(tmp_path, ext):
    tpl = tmp_path / f"base.{ext}"
    if ext == "docx":
        d = Document()
        d.add_paragraph("Hello {{name}}")
    else:
        d = Presentation()
        d.slides.add_slide(d.slide_layouts[0]).shapes.title.text = "Hello {{name}}"
    d.save(tpl)
    src = Template.open(tpl)

    def records():
        row = {}
        for n in range(25):
            row.update(name=f"Item & {n}", index=n)
            yield row

    src.render_many(records(), tmp_path, "out{index}." + ext, workers=4, compression=0)
    for n in range(25):
        f = tmp_path / f"out{n}.{ext}"
        check(f)
        value = (
            docx.Document(f).paragraphs[0].text
            if ext == "docx"
            else pptx.Presentation(f).slides[0].shapes.title.text
        )
        assert value == f"Hello Item & {n}"
        with ZipFile(f) as z:
            assert (
                z.getinfo(
                    "word/document.xml" if ext == "docx" else "ppt/slides/slide1.xml"
                ).compress_type
                == 0
            )
    with pytest.raises(ValueError):
        src.render_many([], tmp_path, "{index}", workers=0)
    with pytest.raises(ValueError):
        src.render_many([{"name": "../escape"}], tmp_path, "{name}", workers=2)
    with pytest.raises(KeyError):
        src.render_many([{}], tmp_path, "missing." + ext, workers=2)
    assert not (tmp_path / ("missing." + ext)).exists()


def test_duplicate_output_order(tmp_path):
    d = Document()
    d.add_paragraph("{{n}}")
    f = tmp_path / "base.docx"
    d.save(f)
    Template.open(f).render_many(
        ({"n": i} for i in range(10)), tmp_path, "same.docx", workers=3
    )
    assert docx.Document(tmp_path / "same.docx").paragraphs[0].text == "9"
