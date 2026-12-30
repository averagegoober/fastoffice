"""Run python benchmarks/run.py report table deck docx pptx 10000 1000000."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil


def worker(case, fast, root):
    ppt = case in ("deck", "pptx")
    if fast:
        import fastoffice as lib
    elif ppt:
        import pptx as lib
    else:
        import docx as lib
    factory = lib.Presentation if ppt else lib.Document

    def new():
        return factory(streaming=True) if fast else factory()

    dest = root / ("out.pptx" if ppt else "out.docx")
    template = root / ("base.pptx" if ppt else "base.docx")
    lines = [
        "The regional teams submitted their results for the quarterly review."
    ] * 10
    count = 1000 if case in ("docx", "pptx") else 1
    proc = psutil.Process()
    start = time.perf_counter()
    if count > 1:
        reuse = os.getenv("TEMPLATE_MODE", "default") == "reuse"
        cold = os.getenv("TEMPLATE_MODE", "default") == "cold"
        if fast and not cold:
            tpl = lib.Template.open(template)
        elif not fast and reuse:
            obj = factory(template)
        bulk = fast and not cold and bool(os.getenv("BULK_WORKERS"))
        if bulk:
            tpl.render_many(
                ({"name": str(i)} for i in range(count)),
                root,
                "{name}." + case,
                workers=int(os.environ["BULK_WORKERS"]),
            )
            dest = root / f"{count - 1}.{case}"
        for i in range(0 if bulk else count):
            dest = root / f"{i}.{case}"
            if fast:
                if cold:
                    tpl = lib.Template.open(template)
                obj = tpl.render({"name": str(i)})
            else:
                if not reuse:
                    obj = factory(template)
                run = (
                    obj.slides[0].shapes.title.text_frame.paragraphs[0]
                    if ppt
                    else obj.paragraphs[0]
                ).runs[0]
                run.text = (
                    f"Hello {i}" if reuse else run.text.replace("{{name}}", str(i))
                )
            obj.save(dest)
    else:
        obj = new()
        if case == "report":
            for i in range(500):
                if i:
                    obj.add_page_break()
                obj.add_heading(f"Section {i}", 1)
                if fast:
                    obj.add_paragraphs(lines)
                else:
                    for line in lines:
                        obj.add_paragraph(line)
        elif case == "deck":
            for i in range(200):
                s = obj.slides.add_slide(obj.slide_layouts[0])
                s.shapes.title.text = f"Slide {i}"
                s.placeholders[1].text = lines[0]
        else:
            n = 100000 if case == "table" else int(case)
            data = ([str(i + j) for j in range(10)] for i in range(0, n, 10))
            if fast:
                obj.add_table(data)
            else:
                t = obj.add_table(rows=n // 10, cols=10)
                t.style = "Table Grid"
                for row, values in zip(t.rows, data):
                    for cell, value in zip(row.cells, values):
                        cell.text = value
        obj.save(dest)
    elapsed = time.perf_counter() - start
    mem = proc.memory_info()
    peak = (
        mem.peak_wset
        if os.name == "nt"
        else __import__("resource").getrusage(0).ru_maxrss
        * (1 if sys.platform == "darwin" else 1024)
    )
    size = (
        sum((root / f"{i}.{case}").stat().st_size for i in range(count))
        if count > 1
        else dest.stat().st_size
    )
    if ppt:
        import pptx

        result = pptx.Presentation(dest)
        assert len(result.slides) == (200 if case == "deck" else 1)
        assert result.slides[-1].shapes.title.text == (
            "Slide 199" if case == "deck" else "Hello 999"
        )
    elif case != "1000000":
        import docx

        result = docx.Document(dest)
        if case == "report":
            assert len(result.paragraphs) == 5999
        elif case == "docx":
            assert result.paragraphs[0].text == "Hello 999"
        else:
            assert len(result.tables[0].rows) == n // 10
    print(
        json.dumps([case, fast, round(elapsed, 4), round(peak / 1048576, 2), size]),
        flush=True,
    )


if __name__ == "__main__":
    if sys.argv[1] == "worker":
        worker(sys.argv[2], int(sys.argv[3]), Path(sys.argv[4]))
    else:
        for case in sys.argv[1:]:
            for fast in [1] if case.isdigit() or os.getenv("FAST_ONLY") else [1, 0]:
                if fast and os.getenv("BASELINE_ONLY"):
                    continue
                for rep in range(int(os.getenv("REPS", "4"))):
                    with tempfile.TemporaryDirectory() as d:
                        if case == "docx":
                            import docx

                            obj = docx.Document()
                            obj.add_paragraph("Hello {{name}}")
                            obj.save(Path(d) / "base.docx")
                        if case == "pptx":
                            import pptx

                            obj = pptx.Presentation()
                            obj.slides.add_slide(
                                obj.slide_layouts[0]
                            ).shapes.title.text = "Hello {{name}}"
                            obj.save(Path(d) / "base.pptx")
                        subprocess.run(
                            [sys.executable, __file__, "worker", case, str(fast), d],
                            check=True,
                        )
