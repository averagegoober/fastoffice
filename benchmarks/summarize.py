"""Summarize the recorded milestone runs, dropping the first repetition."""

import json
from pathlib import Path
from statistics import median


def rows(filename, case, fast):
    lines = Path(__file__).with_name(filename + ".jsonl").read_text().splitlines()
    data = [json.loads(line) for line in lines]
    return [r[2:] for r in data if r[:2] == [case, fast]][1:]


def summarize(data):
    times, mem, sizes = zip(*data)
    return median(times), min(times), max(times), median(mem), median(sizes)


for case, baseline in [
    ("report", "word"),
    ("table", "word"),
    ("deck", "deck"),
    ("docx", "templates"),
    ("pptx", "powerpoint"),
]:
    a = summarize(rows("deck" if case == "deck" else "release", case, 1))
    b = summarize(rows(baseline, case, 0))
    print(case, a, b, round(b[0] / a[0], 1))
    if case in ("docx", "pptx"):
        reuse = summarize(rows("reuse", case, 0))
        cold = summarize(rows("cold", case, 1))
        print("reuse", case, a, reuse, round(reuse[0] / a[0], 1))
        print("cold", case, cold, b, round(b[0] / cold[0], 1))
for case in ("10000", "1000000"):
    print(case, summarize(rows("release", case, 1)))
