"""Run against test output with local Open XML SDK 2.20 and LibreOffice."""

import os
import subprocess
import sys
from pathlib import Path

import clr

clr.AddReference(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF\WindowsBase.dll")
clr.AddReference(
    str(
        Path(
            os.getenv("OPENXML_DLL", ".local/sdk/lib/net46/DocumentFormat.OpenXml.dll")
        ).resolve()
    )
)
from DocumentFormat.OpenXml import FileFormatVersions
from DocumentFormat.OpenXml.Packaging import (
    PresentationDocument,
    WordprocessingDocument,
)
from DocumentFormat.OpenXml.Validation import OpenXmlValidator

validator = OpenXmlValidator(FileFormatVersions.Office2016)
errors = []
for name in sys.argv[1:]:
    path = Path(name).resolve()
    cls = WordprocessingDocument if path.suffix == ".docx" else PresentationDocument
    doc = cls.Open(str(path), False)
    try:
        for e in validator.Validate(doc):
            errors.append(
                (
                    name,
                    str(e.Part.Uri) if e.Part else "",
                    e.Path.XPath if e.Path else "",
                    e.Description,
                )
            )
    finally:
        doc.Dispose()
    if not os.getenv("SCHEMA_ONLY"):
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            profile = Path(d).resolve() / "profile"
            subprocess.run(
                [
                    os.getenv("SOFFICE", ".local/lo/program/soffice.com"),
                    "-env:UserInstallation=" + profile.as_uri(),
                    "--headless",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    d,
                    str(path),
                ],
                check=True,
                timeout=120,
            )
            pdf = Path(d) / path.with_suffix(".pdf").name
            assert pdf.read_bytes().startswith(b"%PDF")
print(errors[:10])
assert not errors, len(errors)
assert len(sys.argv) > 1
