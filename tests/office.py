"""Read-only native Office smoke check on trusted generated fixtures only."""

import sys
from pathlib import Path

from win32com.client import DispatchEx

for name in sys.argv[1:]:
    path = Path(name).resolve()
    if path.suffix == ".docx":
        app = DispatchEx("Word.Application")
        try:
            app.DisplayAlerts = -1  # wdAlertsAll, no automatic repair request
            app.AutomationSecurity = 3
            doc = app.Documents.Open(str(path), False, True, False)
            try:
                print(path.name, doc.ComputeStatistics(2), "pages", flush=True)
            finally:
                doc.Close(False)
        finally:
            app.Quit(False)
    else:
        app = DispatchEx("PowerPoint.Application")
        old = app.DisplayAlerts
        security = app.AutomationSecurity
        try:
            app.DisplayAlerts = 2  # ppAlertsAll
            app.AutomationSecurity = 3
            doc = app.Presentations.Open(str(path), True, False, False)
            try:
                print(path.name, doc.Slides.Count, "slides", flush=True)
            finally:
                doc.Close()
        finally:
            app.AutomationSecurity = security
            app.DisplayAlerts = old
