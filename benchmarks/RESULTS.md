# fastoffice 0.1.0 local benchmarks

Windows x64, AMD Ryzen 7 7445HS, CPython 3.12.10, release build with fat LTO and one codegen unit. Comparisons use python-docx 1.2.0 and python-pptx 1.0.2. These are local results for the cases in run.py. They do not predict performance on arbitrary documents.

## Matched workloads

Times are seconds. Each cell with two results gives fastoffice first and the original library second. Memory is peak process working set in MiB. File size is in bytes, summed across all 1,000 outputs for each template test.

| Workload | Seconds | Speedup | Peak MiB | Bytes |
|---|---:|---:|---:|---:|
| 500-page report | 0.0147 / 2.3905 | 162.6× | 26.25 / 38.95 | 44,154 / 40,342 |
| 100,000 Word cells | 0.0697 / 14.0768 | 202.0× | 26.57 / 190.11 | 318,331 / 324,314 |
| 200 slides | 0.0263 / 0.5923 | 22.5× | 27.07 / 42.16 | 200,447 / 203,614 |
| DOCX template, reuse both | 1.6939 / 12.9673 | 7.7× | 26.57 / 35.43 | 36,591,149 / 36,585,097 |
| PPTX template, reuse both | 2.5058 / 6.4203 | 2.6× | 26.68 / 36.75 | 28,244,302 / 28,237,786 |
| DOCX template, reopen both | 3.6475 / 41.5222 | 11.4× | 27.46 / 178.75 | 36,591,149 / 36,585,097 |
| PPTX template, reopen both | 3.1178 / 23.1321 | 7.4× | 27.09 / 101.17 | 28,244,302 / 28,237,786 |

The 10× goal was missed for both reused templates and the reopened PPTX workload. Comparing a cached native template to reopening each original gives 24.5× and 9.2× respectively. Those comparisons change caching strategies, so use the table above for like-for-like decisions.

## Variability

| Case | fastoffice time range | Original time range |
|---|---:|---:|
| Report | 0.0141–0.0185 | 2.3760–2.4426 |
| Table | 0.0671–0.0740 | 13.6217–14.9152 |
| Deck | 0.0249–0.0686 | 0.4880–0.6355 |
| DOCX reuse | 1.5251–2.5636 | 12.8778–13.1660 |
| PPTX reuse | 2.3807–2.7131 | 5.9265–8.3267 |
| DOCX reopen | 3.5147–4.0302 | 39.5374–43.6385 |
| PPTX reopen | 2.8883–3.4051 | 21.3541–23.7785 |

Streaming Word tables used median peaks of 26.62, 26.57 and 26.52 MiB at 10,000, 100,000 and 1,000,000 cells. The last test is a memory stress test only. Its 100,000 rows exceed Word's practical single-table limits and it is excluded from interoperability claims.

## Method

Each series drops the first run and reports the median of the next three isolated worker processes. Timings include construction, formatting, serialization, and saving to local temporary files. Imports, template fixture creation and reopening for verification are outside the timer. Windows peak working set includes interpreter and imports, sampled before validation. Normal DEFLATE defaults are used. Outputs have equivalent content with distinct markup and package metadata.

The report has one heading and ten repeated paragraphs per page with explicit page breaks. The table uses 10,000 rows of ten decimal strings generated lazily. The deck has a title and subtitle per slide. The originals use public row and cell APIs. fastoffice uses streaming and bulk calls. Both template formats contain a single greeting with one text field. Reuse in the originals directly updates that same run. Each timed fill writes a unique file. The worker reopens the final output of each series with the original library. The report and deck were also opened in Word and PowerPoint and counted as 500 pages and 200 slides.

The machine was shared with other build and verification work, including overlapping benchmark series. Runs were collected at different milestones. Filesystem and scheduling effects can be substantial, particularly for 1,000 file saves. For production sizing rerun on a quiet target host with representative data.

Run `python benchmarks/summarize.py` to recompute medians and ranges. The raw JSONL columns are case, native flag, seconds, MiB and bytes. release.jsonl holds final native numbers except for the deck, which uses deck.jsonl for both implementations. Original rows come from word.jsonl, templates.jsonl and powerpoint.jsonl. reuse.jsonl and cold.jsonl supply the extra matched template cases. Earlier development measurements remain in the raw logs for transparency.

