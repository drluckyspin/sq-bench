"""Compare two runs file by file: did any tool's answer change?

Only copies tested in both are compared, so a quick run can be checked against a published full one.
A published run may have tested only some tools. Missing DuckDB and Python answers come from results/,
the original run of all three, because their versions are pinned. Missing sq answers aren't compared.
Data.gov files that have changed upstream since the sample was pinned are left out.
Exits 1 if any answer differs, or if there's nothing to compare.
"""
import csv
import gzip
import json
import sys

from .config import ALL_DATASETS, ALL_METHODS, ROOT

SHOW = 10
ORIGINAL = ROOT / "results"
PINNED_METHODS = {"duckdb", "python"}   # the same versions in every run, unlike sq


def load(results, dataset):
    """{(id, copy, method): answer}, where an answer is 1, 0 or the kind of error."""
    out = {}
    for path in sorted((results / dataset).glob("detections*.jsonl*")):
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue   # cut short when a run was killed
                answer = r["pred"] if r["pred"] is not None else (r["error"] or "error").split(":")[0]
                out[(r["id"], r["copy"], r["method"])] = answer
    return out


def drifted(results):
    path = results / "datagov" / "fetch_log.csv"
    if not path.exists():
        return set()
    with open(path, newline="") as fh:
        # A file that was fetched again has several rows. The last one counts.
        last = {r["id"]: r["status"] for r in csv.DictReader(fh)}
    return {i for i, status in last.items() if status.endswith("_changed")}


def main(base, new):
    for path in (base, new):
        if not path.is_dir():
            sys.exit("ERROR: no such run: %s" % path)
    print("Base: %s\nNew:  %s" % (base, new))
    skip = drifted(base) | drifted(new)
    compared = changed = 0
    left_out = set()
    for ds in ALL_DATASETS:
        a, b = load(base, ds), load(new, ds)
        missing = {k[2] for k in b} - {k[2] for k in a}
        if missing:
            original = {k: v for k, v in load(ORIGINAL, ds).items() if k[2] in missing & PINNED_METHODS}
            a.update(original)
            for method in sorted(missing):
                print("%-8s %-7s not in %s, %s" % (ds, method, base, "so compared with %s" % ORIGINAL.name
                      if any(k[2] == method for k in original) else "so not compared"))
        if ds == "datagov":
            left_out = {k[0] for k in a.keys() & b.keys()} & skip
        for method in ALL_METHODS:
            common = sorted(k for k in a.keys() & b.keys()
                            if k[2] == method and not (ds == "datagov" and k[0] in skip))
            if not common:
                continue
            diff = [k for k in common if a[k] != b[k]]
            compared += len(common)
            changed += len(diff)
            print("%-8s %-7s %6d copies in both, %d answers differ" % (ds, method, len(common), len(diff)))
            for k in diff[:SHOW]:
                print("    %s (%s): %s -> %s" % (k[0], k[1], a[k], b[k]))
            if len(diff) > SHOW:
                print("    ... and %d more" % (len(diff) - SHOW))
    if left_out:
        print("Left out %d Data.gov files that changed upstream." % len(left_out))
    if not compared:
        print("Nothing to compare: the two runs have no files and tools in common.")
        return 1
    print("\nSAME" if not changed else "\nDIFFERENT: %d of %d answers" % (changed, compared))
    return 1 if changed else 0
