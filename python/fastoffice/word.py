import re
from functools import lru_cache
from xml.sax.saxutils import escape

from ._native import Body
from .shared import PIC, A, Package, W, base, rel


@lru_cache(maxsize=256)
def style_id(name):
    if not name:
        return ""
    return name.replace(" ", "")


def flag(mask):
    return property(
        lambda r: r.body.flag(r.i, r.j, mask),
        lambda r, v: r.body.flag(r.i, r.j, mask, v),
    )


class Run:
    def __init__(self, body, i, j):
        self.body, self.i, self.j = body, i, j

    bold = flag(1)
    italic = flag(2)
    underline = flag(4)


class Paragraph:
    def __init__(self, body, i):
        self.body, self.i = body, i

    def add_run(self, text=""):
        return Run(self.body, self.i, self.body.run(self.i, text))


class Container:
    def add_paragraph(self, text="", style=None):
        return Paragraph(self.body, self.body.paragraph(text, style_id(style)))

    def add_paragraphs(self, items, style=None):
        self.body.paragraphs(items, style_id(style))

    def add_table(self, rows_data, style="Table Grid"):
        self.body.table(rows_data, style_id(style))


class Story(Container):
    def __init__(self, doc, kind, i):
        self.body = Body(doc.streaming)
        tag = "hdr" if kind == "header" else "ftr"
        self.rid = f"{kind}{i}"
        name = f"{self.rid}.xml"
        doc.rels.append(rel(self.rid, kind, name))
        doc.override("word/" + name, "wordprocessingml." + kind)
        doc.parts.append(
            ("word/" + name, f'<w:{tag} xmlns:w="{W}">', self.body, f"</w:{tag}>")
        )


class Section:
    def __init__(self, doc, i):
        self.doc, self.i = doc, i
        self.stories = {}

    def _get(self, k):
        if k not in self.stories:
            if self is not self.doc.sections[-1]:
                raise ReferenceError("section already closed")
            self.stories[k] = Story(self.doc, k, self.i)
        return self.stories[k]

    header = property(lambda self: self._get("header"))
    footer = property(lambda self: self._get("footer"))

    def xml(self):
        refs = "".join(
            f'<w:{k}Reference w:type="default" r:id="{self.stories[k].rid}"/>'
            for k in ("header", "footer")
            if k in self.stories
        )
        return f'<w:sectPr>{refs}<w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>'


class Document(Package, Container):
    ext, folder, main = "docx", "word", "document.xml"

    def __init__(self, streaming=False, compression=6):
        super().__init__(streaming, compression)
        self.body = Body(streaming)
        self.sections = [Section(self, 1)]
        self.styles = {}

    def add_style(self, name, bold=False, italic=False):
        sid = style_id(name)
        if (
            not re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,127}", sid)
            or sid in self.styles
            or f'w:styleId="{sid}"' in base("docx", "word/styles.xml")
        ):
            raise ValueError("invalid or duplicate style name")
        props = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "")
        self.styles[sid] = (
            f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{escape(name)}"/><w:basedOn w:val="Normal"/><w:rPr>{props}</w:rPr></w:style>'
        )

    def add_heading(self, text="", level=1):
        if not isinstance(level, int) or not 0 <= level <= 9:
            raise ValueError("heading level must be 0..9")
        return self.add_paragraph(text, f"Heading{level}" if level else "Title")

    def add_list(self, items, numbered=False):
        self.add_paragraphs(items, "List Number" if numbered else "List Bullet")

    def _append(self, s):
        self.body.commit()
        self.body.xml(s)

    def add_page_break(self):
        self._append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')

    def add_section(self):
        self._append("<w:p><w:pPr>" + self.sections[-1].xml() + "</w:pPr></w:p>")
        self.sections.append(Section(self, len(self.sections) + 1))
        return self.sections[-1]

    def add_picture(self, path, width=None, height=None):
        i, target, w, h = self.image(path, width, height)
        self.rels.append(rel(f"img{i}", "image", target))
        self._append(f'''<w:p><w:r><w:drawing><wp:inline xmlns:a="{A}" xmlns:pic="{PIC}">
        <wp:extent cx="{w}" cy="{h}"/><wp:docPr id="{i}" name="Picture {i}"/>
        <a:graphic><a:graphicData uri="{PIC}"><pic:pic><pic:nvPicPr><pic:cNvPr id="{i}" name="Picture {i}"/><pic:cNvPicPr/></pic:nvPicPr>
        <pic:blipFill><a:blip r:embed="img{i}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>
        <pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>
        </pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>''')

    def save(self, path):
        if self.styles:
            self.xml["word/styles.xml"] = base("docx", "word/styles.xml").replace(
                "</w:styles>", "".join(self.styles.values()) + "</w:styles>"
            )
        head = base("docx", "word/document.xml").split("<w:body>")[0] + "<w:body>"
        tail = self.sections[-1].xml() + "</w:body></w:document>"
        self._save(path, self.parts + [("word/document.xml", head, self.body, tail)])
