# fastoffice

**Generate Word reports and PowerPoint decks from Python, with a Rust core.** Stream rows from a generator, turn a table into a slide, or fill thousands of copies of a template. The wheel runs without Microsoft Office, LibreOffice, python-docx or python-pptx.

[Release v0.1.1](https://github.com/averagegoober/fastoffice/releases/tag/v0.1.1) · [Word](#word) · [PowerPoint](#powerpoint) · [Templates](#fill-a-template) · [Benchmarks](#benchmarks)

## Install

For **Windows x64 with CPython 3.10+**, install the wheel from GitHub Releases in your virtual environment. The wheel uses the CPython stable ABI and was tested on Python 3.12.

```sh
python -m pip install "https://github.com/averagegoober/fastoffice/releases/download/v0.1.1/fastoffice-0.1.1-cp310-abi3-win_amd64.whl"
python -c "from fastoffice import Document, Presentation, Template"
```

To build from source, install Rust, a native linker and Python 3.10+ first. Other platforms have not been verified.

```sh
git clone --branch v0.1.1 https://github.com/averagegoober/fastoffice.git
cd fastoffice
python -m pip install .
```

For development, activate your virtual environment, install maturin and run `maturin develop --release`. On Windows GNU, put MinGW gcc and dlltool on PATH.

## Quick start

```python
from fastoffice import Document

report = Document(streaming=True)
report.add_heading("Dispatch summary")
report.add_table([["Depot", "Packages"], ["North", 142], ["South", 98]])
report.save("dispatch.docx")
```

| Use case | Start with |
|---|---|
| Export a database query to Word | Pass an iterator of rows to `add_table` in streaming mode |
| Create a weekly review deck | Use a built-in slide layout and set the title and placeholders |
| Personalize letters or presentations | Open a template once and call `render_many` |
| Port an existing script | Keep familiar names like `add_heading` and `slides.add_slide`. Replace per-cell edits with complete rows |

## Benchmarks

The table shows **v0.1.0** against python-docx 1.2.0 and python-pptx 1.0.2 on Windows x64, CPython 3.12.10, AMD Ryzen 7 7445HS. Each number is the median of three measured runs after warmup, including file saves. Both sides reused the template in the last two rows.

| Workload | fastoffice 0.1.0 | Original library | Speedup |
|---|---:|---:|---:|
| 500-page report | 14.7 ms | 2.391 s | 162.6× |
| 100,000 Word cells | 69.7 ms | 14.077 s | 202.0× |
| 200 title slides | 26.3 ms | 592.3 ms | 22.5× |
| 1,000 DOCX fills | 1.694 s | 12.967 s | 7.7× |
| 1,000 PPTX fills | 2.506 s | 6.420 s | 2.6× |

**What changed in v0.1.1?** In a separate run, four workers cut the time for 1,000 DOCX fills from 1.754 s to 1.081 s and PPTX fills from 1.864 s to 0.969 s. Peak memory grew by about 2 MiB. The sequential PPTX results varied too much to establish a gain.

These are local measurements on simple, repetitive documents. Results depend on content and storage. See the [original workloads and memory measurements](benchmarks/RESULTS.md), [paired release comparison](benchmarks/REVIEW.md) and [reproduction instructions](tests/README.md).

## How it works

1. Python passes a batch of paragraphs or rows through PyO3 in one call. Rust writes XML with quick-xml and reuses buffers instead of building a Python object per cell.
2. Streaming mode moves completed content to temporary storage. The current paragraph or slide stays editable until the next block is added.
3. For templates, Rust records the positions of fields once. Each fill rewrites the affected XML and copies unchanged compressed entries directly into the ZIP package.
4. Native saves release the GIL. A temporary file beside the destination allows an atomic replacement after a successful save.

## Word

```python
from fastoffice import Document
from fastoffice.shared import Inches

with Document(streaming=True, compression=6) as report:
    report.sections[0].header.add_paragraph("Quarterly report")
    report.add_heading("Regional results", level=1)
    p = report.add_paragraph("Revenue grew by ")
    p.add_run("12 percent").bold = True
    report.add_list(["Review targets", "Update forecasts"], numbered=True)
    report.add_table([["Region", "Sales"], ["East", 230], ["West", 190]])
    report.add_page_break()
    report.add_style("Finding", italic=True)
    report.add_paragraphs(["Strong demand", "Stable prices"], style="Finding")
    report.add_section().footer.add_paragraph("Appendix")
    report.add_table(([i, i * 2] for i in range(10000)))
    report.save("report.docx")
```

`add_picture("photo.png", width=Inches(3))` accepts PNG and common JPEG files. Keep source files available and unchanged through save. Multiple uses of the same resolved image path share a single media entry, with independent display sizes. Width and height use EMUs. Helpers include Inches, Pt and Cm. A single supplied dimension preserves aspect ratio. Images without explicit sizes assume 96 dpi.

Use standard mode (the default) for editing prior run formatting and slide text through handles. In streaming mode adding the next Word block commits the previous paragraph. Adding the next slide commits the previous slide. Mutating a committed handle raises ReferenceError. Call save explicitly, including inside a with block. Finish configuring sections before starting the next section.

Bulk Word input accepts iterables of rectangular rows of up to 63 cells. Cell values are converted with str(). Streaming tables write directly to the document spool. A failed row or iterator rolls back the whole table. Paragraph batches commit incrementally, so discard the document after a failed generator if partial input is unacceptable. Prefer generators to avoid materializing the input. The library does not paginate oversized tables or enforce every application's document limits.

## PowerPoint

```python
from fastoffice import Presentation
from fastoffice.shared import Inches as I
from fastoffice.enum.shapes import MSO_SHAPE

deck = Presentation(streaming=True)
slide = deck.slides.add_slide(deck.slide_layouts[0])
slide.shapes.title.text = "Regional results"
slide.placeholders[1].text = "Quarterly review"
slide = deck.slides.add_slide(deck.slide_layouts[6])
slide.shapes.add_textbox(I(1), I(1), I(4), I(1)).text = "Sales"
slide.shapes.add_shape(MSO_SHAPE.OVAL, I(6), I(1), I(2), I(1)).text = "420"
slide.shapes.add_table([["East", 230], ["West", 190]], I(1), I(3), I(8), I(2))
deck.save("review.pptx")
```

The bundled 4:3 theme has 11 layouts. Use `slide.shapes.add_picture(path, left, top, width=None, height=None)` for images. Tables accept data directly. Shapes include rectangle, rounded rectangle, oval, triangle, diamond and right arrow. Text boxes support plain multiline text. Full editing parity with the original libraries, custom masters, charts, SmartArt authoring, tracked changes and animation authoring are outside this release.

## Fill a template

Write literal `{{name}}` fields in the Word body, tables, headers or footers, or in slide text. Use alphanumeric keys with optional underscores, periods or hyphens. Values are plain text, escaped automatically. A field can span formatted runs within a paragraph. New text inherits the first run's formatting.

```python
from fastoffice import Document, Template

# Or use an existing document that contains {{name}}.
letter = Document()
letter.add_paragraph("Welcome, {{name}}!")
letter.save("letter.docx")

tpl = Template.open("letter.docx")
tpl.render({"name": "Ada"}).save("ada.docx")
tpl.render_many([{"name": "Sam"}, {"name": "Elena"}],
                output_dir="letters", filename="{name}.docx", workers=4)
```

By default, render_many processes records sequentially. Set workers to an integer from 1 to 32 to overlap saves for separate files. The parallel path queues at most twice the worker count and snapshots each row before advancing the iterator. Each worker needs its own ZIP buffer. If a job fails, pending work is cancelled where possible. Already running jobs may still publish their files. The optional compression argument defaults to 6.

Use unique trusted filename patterns. Files with the same name are replaced. Missing keys raise KeyError at save. Invalid inputs raise ValueError, TypeError or OverflowError and filesystem failures raise OSError. Each save writes a temporary file beside the target and replaces the target on success. Errors in render_many leave earlier successful files in place.

The opener validates ZIP size and XML structure, with a 256 MiB default compressed and total decompressed budget, 64 MiB per entry, 10,000 entries and XML depth 128. Pass max_bytes to change the overall budget up to 1 GiB. Target conventional UTF-8 OOXML packages. Encrypted, digitally signed, macro-enabled and ZIP64 templates are unsupported. Do not treat the library as a sanitizer. External links and other embedded content can survive a round trip. Untouched entries retain compressed payloads, while ZIP directory metadata may change. Raw copying avoids recompression. Initial opening still inflates entries once for safety checks. Complex field codes, arbitrary custom XML, slide notes and templating expressions are outside the fill API.

## Performance and resource use

Compression ranges from 0 (stored) through 9 for newly written XML. Bundled or preserved parts retain original compression. New media uses stored entries. Save and native template processing release the GIL. Python iteration, input conversion and metadata assembly still use it. Avoid mutating an object during save.

Streaming uses temporary disk for Word content and a shared spool for completed slides. Memory depends on active content, unique styles, media and package metadata. One PowerPoint table must fit in memory on its active slide. Reusable templates keep the source archive and selected XML in RAM. ZIP header updates stay in memory for the first 1 MiB. Larger packages continue directly in the temporary destination. The shared slide spool switches to disk above 512 KiB. Templates with no fields are copied verbatim.

See [0.1.1 comparison](benchmarks/REVIEW.md), [original library benchmarks](benchmarks/RESULTS.md) and [test instructions](tests/README.md). The default packages are distributed with python-docx 1.2.0 and python-pptx 1.0.2. Their MIT notices are included alongside them in python/fastoffice.

