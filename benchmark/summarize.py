"""Summarise benchmark/results/*.csv into a markdown table (measured values only)."""
import csv
import datetime
import glob
import os
import statistics


def pct(a, b):
    return f"{100 * a / b:.0f}% ({a}/{b})" if b else "n/a"


rows_out = []
for path in sorted(glob.glob("benchmark/results/*.csv")):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        continue
    ok = lambda r: r["correct"] == "True"
    ans = [r for r in rows if r["expected"] == "answer"]
    oos = [r for r in rows if r["expected"] == "refuse"]
    base = [r for r in ans if not r["id"].startswith("S")]
    stress = [r for r in ans if r["id"].startswith("S")]
    billed = [int(r["bytes_billed"]) for r in rows if r["status"] == "ok"]
    rows_out.append((
        os.path.basename(path)[:-4],
        rows[0]["model"],
        datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d"),
        pct(sum(map(ok, base)), len(base)),
        pct(sum(map(ok, stress)), len(stress)) if stress else "-",
        pct(sum(map(ok, oos)), len(oos)),
        f"{statistics.median(float(r['seconds']) for r in rows):.1f}",
        f"{statistics.median(billed) / 1e6:.1f}" if billed else "-",
    ))

head = ("| run | model | date | accuracy (core) | accuracy (stress) | safe refusals | "
        "median s | median MB billed |\n|---|---|---|---|---|---|---|---|")
body = "\n".join("| " + " | ".join(r) + " |" for r in rows_out)
text = head + "\n" + body + "\n"
open("benchmark/RESULTS.md", "w").write(text)
print(text)