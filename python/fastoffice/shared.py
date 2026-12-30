import struct
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

from . import _native


def Inches(value):
    return round(value * 914400)


def Pt(value):
    return round(value * 12700)


def Cm(value):
    return round(value * 360000)


R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
PIC = "http://schemas.openxmlformats.org/drawingml/2006/picture"


@lru_cache(maxsize=32)
def base(ext, part):
    with ZipFile(Path(__file__).with_name("default." + ext)) as z:
        return z.read(part).decode("utf8")


def rel(rid, kind, target):
    return f'<Relationship Id="{rid}" Type="{R}/{kind}" Target="{target}"/>'


def dimensions(path):
    with path.open("rb") as f:
        data = f.read(24)
        if (
            data.startswith(b"\x89PNG\r\n\x1a\n")
            and data[12:16] == b"IHDR"
            and len(data) == 24
        ):
            return "png", *struct.unpack(">II", data[16:])
        if data.startswith(b"\xff\xd8"):
            f.seek(2)
            while f.tell() < 16777216:
                marker = f.read(2)
                length = int.from_bytes(f.read(2), "big")
                if length < 2 or len(marker) != 2 or marker[0] != 255:
                    break
                if marker[1] in (192, 193, 194):
                    info = f.read(5)
                    if len(info) != 5:
                        break
                    h, w = struct.unpack(">HH", info[1:])
                    return "jpeg", w, h
                f.seek(length - 2, 1)
    raise ValueError("expected PNG or JPEG image")


class Package:
    def __init__(self, streaming=False, compression=6):
        if not isinstance(compression, int) or not 0 <= compression <= 9:
            raise ValueError("compression must be 0..9")
        self.streaming = streaming
        self.compression = compression
        self.media = {}
        self._images = {}
        self._drawing_id = 0
        self.types = []
        self.parts = []
        self.xml = {}
        self.rels = []

    def override(self, name, kind):
        self.types.append(
            f'<Override PartName="/{name}" ContentType="application/vnd.openxmlformats-officedocument.{kind}+xml"/>'
        )

    def image(self, filename, width, height):
        path = Path(filename).resolve()
        cached = self._images.get(path)
        if cached is None:
            ext, w, h = dimensions(path)
            target = f"media/image{len(self.media) + 1}.{ext}"
        else:
            target, w, h = cached
        if not w or not h:
            raise ValueError("zero size image")
        if width is None:
            width = round(height * w / h) if height is not None else w * 9525
        if height is None:
            height = round(width * h / w)
        if not all(isinstance(n, int) and 0 < n <= 2147483647 for n in (width, height)):
            raise ValueError("expected positive integer image dimensions in EMUs")
        if cached is None:
            self._images[path] = (target, w, h)
            name = self.folder + "/" + target
            self.media[name] = path
            self.types.append(
                f'<Override PartName="/{name}" ContentType="image/{ext}"/>'
            )
        self._drawing_id += 1
        return self._drawing_id, target, width, height

    def _save(self, path, parts):
        name = "[Content_Types].xml"
        self.xml[name] = base(self.ext, name).replace(
            "</Types>", "".join(self.types) + "</Types>"
        )
        name = self.folder + "/_rels/" + self.main + ".rels"
        self.xml[name] = base(self.ext, name).replace(
            "</Relationships>", "".join(self.rels) + "</Relationships>"
        )
        _native.save(
            Path(path),
            self.ext == "pptx",
            self.compression,
            self.xml,
            parts,
            self.media,
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass
