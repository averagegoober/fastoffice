from collections.abc import Iterable, Mapping, Sequence
from os import PathLike
from typing import TypeAlias

from typing_extensions import Self

from .enum.shapes import MSO_SHAPE

_Path: TypeAlias = str | PathLike[str]
_Rows: TypeAlias = Iterable[Iterable[object]]

class _Package:
    streaming: bool
    compression: int
    def __init__(self, streaming: bool = False, compression: int = 6) -> None: ...
    def __enter__(self) -> Self: ...
    def __exit__(self, *args: object) -> None: ...
    def save(self, path: _Path) -> None: ...

class Run:
    bold: bool
    italic: bool
    underline: bool

class Paragraph:
    def add_run(self, text: str = "") -> Run: ...

class Story:
    def add_paragraph(self, text: str = "", style: str | None = None) -> Paragraph: ...
    def add_paragraphs(
        self, items: Iterable[str], style: str | None = None
    ) -> None: ...
    def add_table(self, rows_data: _Rows, style: str = "Table Grid") -> None: ...

class Section:
    @property
    def header(self) -> Story: ...
    @property
    def footer(self) -> Story: ...

class Document(_Package, Story):
    sections: Sequence[Section]
    def add_style(
        self, name: str, bold: bool = False, italic: bool = False
    ) -> None: ...
    def add_heading(self, text: str = "", level: int = 1) -> Paragraph: ...
    def add_list(self, items: Iterable[str], numbered: bool = False) -> None: ...
    def add_page_break(self) -> None: ...
    def add_section(self) -> Section: ...
    def add_picture(
        self, path: _Path, width: int | None = None, height: int | None = None
    ) -> None: ...

class Layout:
    index: int
    name: str

class Shape:
    text: str

class Shapes:
    title: Shape | None
    def add_shape(
        self, shape_type: MSO_SHAPE | str, left: int, top: int, width: int, height: int
    ) -> Shape: ...
    def add_textbox(self, left: int, top: int, width: int, height: int) -> Shape: ...
    def add_picture(
        self,
        path: _Path,
        left: int,
        top: int,
        width: int | None = None,
        height: int | None = None,
    ) -> None: ...
    def add_table(
        self, rows_data: _Rows, left: int, top: int, width: int, height: int
    ) -> None: ...

class Slide:
    shapes: Shapes
    placeholders: Mapping[int, Shape]

class Slides:
    def __len__(self) -> int: ...
    def __getitem__(self, idx: int) -> Slide: ...
    def add_slide(self, slide_layout: Layout) -> Slide: ...

class Presentation(_Package):
    slides: Slides
    slide_layouts: Sequence[Layout]

class Rendered:
    def save(self, path: _Path, compression: int = 6) -> None: ...

class Template:
    @classmethod
    def open(cls, path: _Path, max_bytes: int = 268435456) -> Template: ...
    def render(self, values: Mapping[str, object]) -> Rendered: ...
    def render_many(
        self,
        records: Iterable[Mapping[str, object]],
        output_dir: _Path,
        filename: str,
        *,
        workers: int = 1,
        compression: int = 6,
    ) -> None: ...
