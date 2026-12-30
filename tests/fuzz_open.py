"""Seeded mutation fuzzing against the release Python extension."""

import io
import random
import tempfile
import zipfile
from pathlib import Path

from fastoffice import Template


def exercise(count=5000):
    rng = random.Random(1993)
    seed = io.BytesIO()
    with zipfile.ZipFile(seed, "w", zipfile.ZIP_DEFLATED) as z:
        for key in ("[Content_Types].xml", "word/document.xml", "_rels/.rels"):
            z.writestr(key, "<p><r><t>{{key}}</t></r></p>")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "case.docx"
        for i in range(count):
            data = bytearray(seed.getvalue())
            for j in range(1 + i % 6):
                data[rng.randrange(len(data))] ^= rng.randrange(1, 256)
            if i % 5 == 0:
                del data[rng.randrange(len(data)) :]
            if i % 7 == 0:
                b = io.BytesIO()
                with zipfile.ZipFile(b, "w") as z:
                    z.writestr("[Content_Types].xml", "<Types/>")
                    z.writestr("_rels/.rels", "<Relationships/>")
                    z.writestr(
                        "word/document.xml",
                        "<p><t>{{key}}</t>"
                        + "".join(rng.choices("<>/{p} &t;😀", k=50))
                        + "</p>",
                    )
                data = b.getvalue()
            f.write_bytes(data)
            try:
                Template.open(f, 1024 * 1024).render({"key": "ok"}).save(
                    Path(d) / "result.docx"
                )
            except (ValueError, OSError, KeyError):
                pass
    print("Fuzz cases completed", count)


if __name__ == "__main__":
    exercise()
