# fastoffice 0.1.1 performance review

The following timings compare the two Windows x64 CPython wheels on the same AMD Ryzen 7 7445HS machine with Python 3.12.10. The [0.1.0 comparisons against the original Python libraries](RESULTS.md) are historical. Do not multiply speedups measured in separate runs.

## Same API and workload

Median wall time includes generation and file saves. The peak columns are median process peak working set in MiB. Output size was unchanged between versions.

| Case | 0.1.0 | 0.1.1 | Time saved | Peak 0.1.0 | Peak 0.1.1 | Bytes |
|---|---:|---:|---:|---:|---:|---:|
| 500-page report | 10.0 ms | 7.9 ms | 21.0% | 26.25 | 26.27 | 44,154 |
| 100,000 Word cells | 39.4 ms | 34.9 ms | 11.4% | 26.54 | 26.84 | 318,331 |
| 200 slides | 35.1 ms | 12.2 ms | 65.2% | 27.05 | 27.44 | 200,447 |
| 1,000 DOCX fills | 2.027 s | 1.682 s | 17.0% | 26.68 | 26.51 | 36,591,149 |
| 1,000 PPTX fills | 1.674 s | 1.578 s | 5.7% | 26.80 | 26.56 | 28,244,302 |
| 1,000,000 Word cells, stress only | 357.5 ms | 289.6 ms | 19.0% | 26.75 | 28.04 | 2,838,026 |

Template tests open one template and render 1,000 distinct files sequentially. Byte counts are totals. A million cells is a streaming stress test only. Its row count exceeds practical Word table limits.

## Optional parallel rendering

The following is a separate comparison of render_many on 0.1.1. These gains are relative to one worker in the same batch API. The default remains one worker. Concurrent output costs roughly 2 MiB of additional peak memory in these examples.

| 1,000 fills | One worker | Four workers | Time saved | Peak MiB, one / four |
|---|---:|---:|---:|---:|
| DOCX | 1.7539 s | 1.0810 s | 38.4% | 26.52 / 28.46 |
| PPTX | 1.8635 s | 0.9694 s | 48.0% | 26.47 / 28.40 |

## Interpretation and reproduction

Each series alternated version or worker order, with isolated Python processes. Drop the first of four observations per setting. Sequential templates were repeated in a second series, pooling the remaining six observations per setting. The first PPTX series alone showed a 10.6% slowdown and the repeat showed a gain. Treat the pooled 5.7% change as inconclusive. Deck times ranged from 11.6 to 33.2 ms for the new wheel and 25.4 to 43.2 ms for the old one. Background work and disk activity varied. These small samples describe this machine only.

Run python benchmarks/review.py to summarize compare.jsonl, template-repeat.jsonl, bulk-1.jsonl and bulk-4.jsonl. To repeat the wheel tests, run python benchmarks/compare.py OLD_WHEEL NEW_WHEEL report table deck 1000000 docx pptx followed by another pass with just docx pptx. For the parallel test set FAST_ONLY=1, REPS=1 and run python benchmarks/run.py docx pptx with BULK_WORKERS set successively to 1, 4, 4, 1, 1, 4, 4, 1. Use trusted local wheels only.

## Verification

The release wheel passed 24 pytest cases. Rust formatting, Clippy with warnings denied, Ruff, and 5,000 seeded mutations passed. Open XML SDK validation and LibreOffice PDF export passed for six fixtures covering generated files, filled templates, image reuse and table rollback. With alerts enabled, native Word and PowerPoint opened those fixtures and counted the benchmark report and deck at 500 pages and 200 slides. The separate cargo-fuzz target was not run.

