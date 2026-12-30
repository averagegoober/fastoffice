# Verification

Install test dependencies using `python -m pip install ".[test]"` or use the local development environment with maturin. From the repository root run:

```sh
cargo clippy --all-targets -- -D warnings
python -m pytest -q tests --basetemp=.local/test-output
python tests/fuzz_open.py
python benchmarks/run.py report table deck docx pptx 10000 1000000
```

Use a new disposable pytest basetemp. Pytest clears it before use. The benchmark defaults to four repetitions. Set REPS, FAST_ONLY=1 or BASELINE_ONLY=1 to narrow a run. TEMPLATE_MODE=reuse or cold applies the same template caching strategy on both sides. Default behavior reuses the native fill plan and reopens the originals.

On Windows, provide the .NET Framework net46 DLL from DocumentFormat.OpenXml 2.20.0 as OPENXML_DLL and the LibreOffice soffice.com path as SOFFICE. The defaults use .local/sdk and .local/lo in this workspace. Pass generated fixtures as positional arguments.

```powershell
$files = Get-ChildItem .local/test-output -Recurse -File | Where-Object Name -Match '^(word.docx|slides.pptx|filled.docx|filled.pptx)$'
.venv/Scripts/python tests/validate.py $files.FullName
.venv/Scripts/python tests/office.py $files.FullName
```

The validator checks Office 2016 schemas and a fresh PDF conversion per file. SCHEMA_ONLY=1 omits LibreOffice. Native smoke tests require installed Word and PowerPoint and should only be run on trusted generated inputs. They open files read-only with alerts enabled.

The deterministic Python mutation harness tests 5,000 cases including malformed XML and compressed ZIP mutations. A separate cargo-fuzz target is provided for nightly Rust and libFuzzer on supported hosts. Seed fuzz/corpus/open with small DOCX and PPTX fixtures and run `cargo +nightly fuzz run open -- -max_len=1048576`. This target was not exercised on Windows.

