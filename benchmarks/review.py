"""Summarize paired wheel measurements. Drop the first sample per series."""

import json
from pathlib import Path
from statistics import median


def read(file):
    return [
        json.loads(line)
        for line in Path(__file__).with_name(file + ".jsonl").read_text().splitlines()
    ]


def stats(values):
    times, peak, size = zip(*values[1:])
    return median(times), median(peak), median(size)


def compare(case, a, b):
    before, after = stats(a), stats(b)
    print(case, before, after, round(100 * (1 - after[0] / before[0]), 1))


original = read("compare")
repeat = read("template-repeat")
for case in ("report", "table", "deck", "1000000", "docx", "pptx"):

    def samples(version, case=case):
        data = [row[2:] for row in original if row[:2] == [version, case]]
        data.extend([row[2:] for row in repeat if row[:2] == [version, case]][1:])
        return data

    compare(case, samples("0.1.0"), samples("0.1.1"))
for case in ("docx", "pptx"):
    compare(
        "bulk " + case,
        *(
            [row[2:] for row in read("bulk-" + workers) if row[0] == case]
            for workers in ("1", "4")
        ),
    )
