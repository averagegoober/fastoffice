import fastoffice
import pptx
import pytest
from fastoffice.enum.shapes import MSO_SHAPE
from fastoffice.shared import Inches as I
from PIL import Image
from test_template import raw
from test_word import check


@pytest.mark.parametrize("stream", [True, False])
def test_slides(stream, tmp_path):
    obj = fastoffice.Presentation(streaming=stream)
    path = tmp_path / "slides.pptx"
    pic = tmp_path / "logo.jpg"
    Image.new("RGB", (25, 30), "green").save(pic)
    title = obj.slides.add_slide(obj.slide_layouts[0])
    title.shapes.title.text = "{{name}}"
    title.placeholders[1].text = "A & B"
    shapes = obj.slides.add_slide(obj.slide_layouts[6]).shapes
    if stream:
        with pytest.raises(ReferenceError):
            title.shapes.title.text = "closed"
    shapes.add_textbox(I(1), I(1), I(4), I(1)).text = "A < B\nline 2"
    shapes.add_shape(MSO_SHAPE.RECTANGLE, I(6), I(1), I(2), I(1)).text = "OK"
    shapes.add_picture(pic, I(1), I(3), I(1))
    shapes.add_table([["one", "two"], [1, 2]], I(3), I(3), I(5), I(2))
    for layout in obj.slide_layouts:
        obj.slides.add_slide(layout)
    obj.save(path)
    obj.save(path)
    check(path)
    d = pptx.Presentation(path)
    assert len(d.slides) == 13
    assert d.slides[0].placeholders[1].text == "A & B"
    s = d.slides[1].shapes
    assert s[0].text == "A < B\nline 2"
    assert s[1].text == "OK"
    assert s[2].image.size == (25, 30)
    assert s[3].table.cell(1, 1).text == "2"
    out = tmp_path / "filled.pptx"
    fastoffice.Template.open(path).render({"name": "Title & subtitle"}).save(out)
    check(out)
    assert pptx.Presentation(out).slides[0].shapes.title.text == "Title & subtitle"
    a, b = raw(path), raw(out)
    assert {k for k in a if a[k] != b[k]} == {"ppt/slides/slide1.xml"}
