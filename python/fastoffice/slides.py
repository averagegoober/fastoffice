from dataclasses import dataclass
from functools import lru_cache
from weakref import proxy
from xml.etree import ElementTree as ET

from ._native import Body, Spool
from .enum.shapes import MSO_SHAPE
from .shared import A, P, Package, R, base, rel

HEAD = f'''<p:sld xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:cSld><p:spTree>
<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'''
TAIL = "</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"
RELS = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'


@dataclass(frozen=True)
class Layout:
    index: int
    name: str
    fields: tuple


@lru_cache(maxsize=11)
def layout(i):
    root = ET.fromstring(base("pptx", f"ppt/slideLayouts/slideLayout{i + 1}.xml"))
    fields = []
    for ph in root.iter("{" + P + "}ph"):
        if ph.get("type") not in ("dt", "ftr", "sldNum", "hdr"):
            fields.append(
                (
                    int(ph.get("idx", "0")),
                    ph.get("type", "obj"),
                    ph.get("orient", "horz"),
                )
            )
    return Layout(i, root[0].get("name", ""), tuple(fields))


class Layouts:
    def __len__(self):
        return 11

    def __getitem__(self, i):
        return layout(range(11)[i])


def xfrm(x, y, w, h, tag="a"):
    if (
        not all(isinstance(a, int) and abs(a) <= 2147483647 for a in (x, y, w, h))
        or min(w, h) <= 0
    ):
        raise ValueError("invalid EMU bounds")
    return (
        f'<{tag}:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></{tag}:xfrm>'
    )


class Shape:
    def __init__(self, body, i, props, ph="", textbox=False):
        self._body = body
        head = f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="Shape {i}"/><p:cNvSpPr txBox="{int(textbox)}"/><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:spPr>{props}</p:spPr><p:txBody><a:bodyPr/><a:lstStyle/>'
        self._index = body.shape(head)

    @property
    def text(self):
        return self._body.shape_get(self._index)

    @text.setter
    def text(self, value):
        self._body.shape_set(self._index, value)


class Shapes:
    def __init__(self, slide):
        self.slide = slide
        self.title = None
        self.n = 1

    def _id(self):
        if self.slide.closed:
            raise ReferenceError("slide committed")
        self.n += 1
        return self.n

    def add_textbox(self, left, top, width, height):
        return Shape(
            self.slide.body,
            self._id(),
            xfrm(left, top, width, height)
            + '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/>',
            textbox=True,
        )

    def add_shape(self, shape_type, left, top, width, height):
        kind = MSO_SHAPE(shape_type).value
        return Shape(
            self.slide.body,
            self._id(),
            xfrm(left, top, width, height)
            + f'<a:prstGeom prst="{kind}"><a:avLst/></a:prstGeom><a:solidFill><a:schemeClr val="accent1"/></a:solidFill>',
        )

    def add_picture(self, path, left, top, width=None, height=None):
        xfrm(left, top, 1, 1)
        i = self._id()
        j, target, w, h = self.slide.prs.image(path, width, height)
        tr = xfrm(left, top, w, h)
        self.slide.rels.append(rel(f"img{j}", "image", "../" + target))
        self.slide.body.xml(f'''<p:pic><p:nvPicPr><p:cNvPr id="{i}" name="Picture {i}"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr>
        <p:blipFill><a:blip r:embed="img{j}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>
        <p:spPr>{tr}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>''')

    def add_table(self, rows_data, left, top, width, height):
        i = self._id()
        tr = xfrm(left, top, width, height, "p")
        self.slide.body.grid(
            f'''<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{i}" name="Table {i}"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>{tr}
        <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr firstRow="1" bandRow="1"><a:tableStyleId>{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}</a:tableStyleId></a:tblPr>
        <a:tblGrid>''',
            width,
            height,
            rows_data,
        )


class Slide:
    def __init__(self, prs, layout, n):
        self.prs = prs
        self.closed = False
        self.body = Body(False)
        self.shapes = Shapes(self)
        self.rels = [
            rel(
                "rId1",
                "slideLayout",
                f"../slideLayouts/slideLayout{layout.index + 1}.xml",
            )
        ]
        self.placeholders = {}
        self.name = f"ppt/slides/_rels/slide{n}.xml.rels"
        for idx, kind, orient in layout.fields:
            ph = f'<p:ph type="{kind}" idx="{idx}" orient="{orient}"/>'
            shape = Shape(self.body, self.shapes._id(), "", ph)
            self.placeholders[idx] = shape
            if kind in ("title", "ctrTitle"):
                self.shapes.title = shape

    def sync(self):
        self.prs.xml[self.name] = RELS + "".join(self.rels) + "</Relationships>"


class Slides:
    def __init__(self, prs):
        self.prs = prs
        self.active = []

    def __len__(self):
        return len(self.prs.parts)

    def __getitem__(self, idx):
        idx = range(len(self))[idx]
        if self.prs.streaming and idx != len(self) - 1:
            raise ReferenceError("slide committed")
        return self.active[-1 if self.prs.streaming else idx]

    def add_slide(self, slide_layout):
        p = self.prs
        if (
            not isinstance(slide_layout, Layout)
            or slide_layout != p.slide_layouts[slide_layout.index]
        ):
            raise ValueError("expected built-in slide layout")
        if self.active and p.streaming:
            prev = self.active[-1]
            prev.sync()
            prev.body.freeze(p.spool)
            prev.closed = True
            # Release the slide/shape cycle as soon as a slide is committed.
            # Shape handles still reject mutations through the frozen Rust body.
            prev.shapes.slide = proxy(prev)
            self.active.clear()
        n = len(self) + 1
        s = Slide(p, slide_layout, n)
        self.active.append(s)
        name = f"slides/slide{n}.xml"
        p.parts.append(("ppt/" + name, HEAD, s.body, TAIL))
        p.rels.append(rel(f"slide{n}", "slide", name))
        p.override("ppt/" + name, "presentationml.slide")
        return s


class Presentation(Package):
    ext, folder, main = "pptx", "ppt", "presentation.xml"

    def __init__(self, streaming=False, compression=6):
        super().__init__(streaming, compression)
        self.spool = Spool() if streaming else None
        self.slide_layouts = Layouts()
        self.slides = Slides(self)

    def save(self, path):
        for s in self.slides.active:
            s.sync()
        ids = "".join(
            f'<p:sldId id="{255 + i}" r:id="slide{i}"/>'
            for i in range(1, len(self.slides) + 1)
        )
        self.xml["ppt/presentation.xml"] = base("pptx", "ppt/presentation.xml").replace(
            "<p:sldSz ", f"<p:sldIdLst>{ids}</p:sldIdLst><p:sldSz "
        )
        self._save(path, self.parts)
