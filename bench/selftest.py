"""Sanity checks that run in seconds, before any big download.

1. Unit checks: record splitting (incl. quoted multi-line fields), sq column-name logic.
2. Detector checks on tiny fixtures with known answers.
3. End-to-end smoke run of make_pairs -> run_detect -> score on a synthetic dataset,
   in a throwaway directory (does not touch data/ or results/).

Usage: python -m bench.selftest --sq /path/to/sq
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from . import detectors
from .make_pairs import split_records

FIXTURES = {
    "numeric_header.csv": ("name,age\nalice,30\nbob,40\ncarol,50\ndave,60\n", True),
    "numeric_noheader.csv": ("alice,30\nbob,40\ncarol,50\ndave,60\n", False),
    "multiline.csv": ('id,note\n1,"line one\nline two"\n2,plain\n3,x\n4,y\n', True),
}

failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sq", required=True)
    args = ap.parse_args()

    print("1. unit checks")
    check([detectors.excel_col(i) for i in (0, 25, 26, 27, 701, 702)] ==
          ["A", "Z", "AA", "AB", "ZZ", "AAA"], "excel column names")
    lines, ends, recs = split_records(FIXTURES["multiline.csv"][0])
    check(len(ends) == 5 and ends[1] == 3, "multi-line quoted field counted as one record")
    check("".join(lines[ends[2]:]).startswith("3,x"), "dropping 3 records keeps raw bytes intact")

    print("2. detector checks")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for name, (body, _) in FIXTURES.items():
            (td / name).write_text(body)
        for name, (_, truth) in FIXTURES.items():
            pred, err = detectors.detect_sq(str(td / name), args.sq)
            check(err is None and pred == truth, "sq on %s -> %s (err=%s)" % (name, pred, err))
            pred, err = detectors.detect_duckdb(str(td / name))
            check(err is None and pred is not None, "duckdb runs on %s -> %s" % (name, pred))
            pred, err = detectors.detect_python(str(td / name))
            check(pred is not None or err, "python runs on %s -> %s %s" % (name, pred, err or ""))

        print("3. end-to-end smoke run")
        data, res = td / "data", td / "results"
        raw = data / "wiki" / "raw"
        raw.mkdir(parents=True)
        import csv as _csv
        import random
        rng = random.Random(1)
        words = ["Paris", "Lagos", "Lima", "Oslo", "Quito", "Hanoi", "Accra", "Riga"]
        with open(data / "wiki" / "manifest.csv", "w", newline="") as fh:
            w = _csv.writer(fh)
            w.writerow(["id", "path"])
            for i in range(30):
                p = raw / ("t%02d.csv" % i)
                rows = ["city,code" if i % 2 else "city,population"]
                for _ in range(8):
                    rows.append("%s,%s" % (rng.choice(words),
                                           rng.choice(words) if i % 2 else rng.randint(1, 9999)))
                p.write_text("\n".join(rows) + "\n")
                w.writerow([p.stem, str(p)])
        env = dict(os.environ, BENCH_DATA=str(data), BENCH_RESULTS=str(res))
        for cmd in (["bench.make_pairs", "wiki"],
                    ["bench.run_detect", "--sq", args.sq, "--jobs", "2", "wiki"],
                    ["bench.score"]):
            p = subprocess.run([sys.executable, "-m"] + cmd, env=env, capture_output=True, text=True)
            check(p.returncode == 0, "python -m %s" % cmd[0] + ("" if p.returncode == 0 else
                                                                  "\n" + p.stdout + p.stderr))
        check((res / "REPORT.md").exists(), "REPORT.md produced")

    if failures:
        print("\nSELFTEST FAILED (%d). Fix before running the real benchmark." % len(failures))
        sys.exit(1)
    print("\nSelftest passed.")


if __name__ == "__main__":
    main()
