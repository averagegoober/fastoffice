"""Alternate two local wheels. Emit JSONL with version, case, time, peak MiB, bytes."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile


def main():
    with tempfile.TemporaryDirectory() as d:
        wheels = sys.argv[1:3]
        if len(wheels) != 2:
            raise SystemExit("Pass two local wheel paths followed by benchmark cases")
        for i, path in enumerate(wheels):
            with ZipFile(path) as archive:
                archive.extractall(Path(d) / str(i))
        for case in sys.argv[3:]:
            for rep in range(int(os.getenv("PAIRS", "4"))):
                for i in [0, 1] if rep % 2 == 0 else [1, 0]:
                    env = dict(
                        os.environ,
                        PYTHONPATH=str(Path(d) / str(i)),
                        REPS="1",
                        FAST_ONLY="1",
                    )
                    raw = subprocess.check_output(
                        [sys.executable, Path(__file__).with_name("run.py"), case],
                        env=env,
                    )
                    result = json.loads(raw)
                    print(
                        json.dumps(
                            [Path(wheels[i]).name.split("-")[1], case, *result[2:]]
                        ),
                        flush=True,
                    )


if __name__ == "__main__":
    main()
