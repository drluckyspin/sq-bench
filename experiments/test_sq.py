"""Test the model for sq once, on GitTables topics that nothing here has used. See sq-model.md.

Run it with .venv-headerlab/bin/python, after `gittables.py fetch` with the same list:

    experiments/test_sq.py run LIST      # run sq's rule and the model
    experiments/test_sq.py unread LIST   # list the files to label in LIST-labels.csv, without who said what
    experiments/test_sq.py report LIST   # write LIST-results.json

It needs a label for each file where sq and the model disagree at any length, and for the first 150 files.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import evaluate
import gittables
import numpy as np
from train import DATA, HERE, run_headerlab

LENGTHS = [2, 3, 6, 256]
RANDOM = 150
NAMES = ["sq", "model"]
DRAWS = 10000
LANGUAGES = ["latin", "arabic", "han"]   # made-up words, see headerlab/disguise.go


def out_file(name, language=""):
    return DATA / ("%s-run%s.jsonl" % (name, language and "-" + language))


def run(name):
    for language in ("", *LANGUAGES):
        run_headerlab(name, out_file(name, language), "-views", "all", "-limits", ",".join(map(str, LENGTHS)),
                      "-models", HERE / "models/sq.json", *(["-disguise", language] if language else []))


def load(name, language=""):
    """{file: {(copy, length): result}}, in the list's random order, without titles and unreadable files"""
    files = defaultdict(dict)
    with open(out_file(name, language)) as fh:
        for r in map(json.loads, fh):
            if r.get("answers"):
                r["answers"]["model"] = r["answers"].pop("sq-model")
            files[r["id"]][r["copy"], r["limit"]] = r
    return {i: f for i, f in files.items() if not any(r.get("error") or r.get("title") for r in f.values())}


def to_read(files):
    ids = list(files)[:RANDOM]
    return ids + [i for i in list(files)[RANDOM:]
                  if any(f["answers"]["sq"] != f["answers"]["model"]
                         for (copy, _), f in files[i].items() if copy == "header")]


def interval(wrong, rng):
    """How many percent fewer errors the model makes than sq, with a 95% interval, over the files."""
    picks = rng.integers(len(wrong), size=(DRAWS, len(wrong)))
    sums = wrong[picks].sum(1)
    total = wrong.sum(0)
    draws = 1 - sums[:, 1] / np.maximum(sums[:, 0], 1)
    return [round(100 * v, 1) for v in (1 - total[1] / total[0], *np.percentile(draws, [2.5, 97.5]))]


def report(name, labels):
    files = load(name)
    missing = [i for i in to_read(files) if i not in labels]
    if missing:
        sys.exit("ERROR: %d files haven't been read" % len(missing))
    unclear = [i for i in files if labels.get(i) == "unclear"]
    files = {i: f for i, f in files.items() if i not in unclear}
    # On files that nobody read, sq and the model agree at every length, so they're taken to be right.
    header = {i: labels[i] == "header" if i in labels else f["header", 256]["answers"]["sq"]
              for i, f in files.items()}
    rng = np.random.default_rng(1)
    out = dict(files=len(files), unclear=len(unclear), read=len(to_read(load(name))), lengths={})
    for n in LENGTHS:
        rows, counts = [], {a: dict(missed=0, native=0, stripped=0) for a in NAMES}
        used = 0
        for i, f in files.items():
            h, d = f["header", n], f["data", n]
            if n != 256 and not h["rows"] == d["rows"] == n:
                continue   # both copies need the same number of rows
            used += 1
            wrong = []
            for a in NAMES:
                miss = header[i] and not h["answers"][a]
                native = not header[i] and h["answers"][a]
                counts[a]["missed"] += miss
                counts[a]["native"] += native
                counts[a]["stripped"] += d["answers"][a]
                wrong.append(miss + native + d["answers"][a])
            rows.append(wrong)
        rows = np.array(rows, float)
        out["lengths"]["whole" if n == 256 else n] = dict(
            files=used, headers=sum(header[i] for i, f in files.items() if n == 256 or
                                    f["header", n]["rows"] == f["data", n]["rows"] == n),
            errors=dict(zip(NAMES, map(int, rows.sum(0)), strict=True)), detail=counts,
            fewer=interval(rows, rng))
    out["languages"] = {}
    for language in LANGUAGES:
        copies = {i: f for i, f in load(name, language).items() if i in files}
        out["languages"][language] = dict(files=len(copies), wrong={
            a: dict(missed=sum(header[i] and not f["header", 256]["answers"][a] for i, f in copies.items()),
                    native=sum(not header[i] and f["header", 256]["answers"][a] for i, f in copies.items()),
                    stripped=sum(f["data", 256]["answers"][a] for f in copies.values())) for a in NAMES})
    # Short names over numbers: headers that sq finds because a value doesn't fit its column's type.
    over = [i for i, f in files.items() if header[i] and f["header", 256]["stage"] == "types"]
    out["over_numbers"] = dict(headers=len(over), missed=[
        i for i in over if not files[i]["header", 256]["answers"]["model"]])
    # All of these were read, so they also show the mistakes that sq and the model share.
    first = [i for i in list(load(name))[:RANDOM] if i in files]
    native = {a: {i for i in first if files[i]["header", 256]["answers"][a] != header[i]} for a in NAMES}
    stripped = {a: sum(files[i]["data", 256]["answers"][a] for i in first) for a in NAMES}
    out["random"] = dict(files=len(first), errors={a: len(native[a]) + stripped[a] for a in NAMES},
                         both_wrong=len(native["sq"] & native["model"]))
    out["fixed"] = sum(f["header", 256]["answers"]["sq"] != header[i] == f["header", 256]["answers"]["model"]
                       for i, f in files.items())
    broken = [i for i, f in files.items()
              if f["header", 256]["answers"]["sq"] == header[i] != f["header", 256]["answers"]["model"]]
    out["broken"] = broken
    return out


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("run", "unread", "report"):
        sys.exit(__doc__)
    command, path = sys.argv[1], Path(sys.argv[2])
    name = gittables.dataset(path)
    evaluate.use_list(path)
    if command == "run":
        run(name)
    elif command == "unread":
        labels = evaluate.read_labels()
        ids = [i for i in to_read(load(name)) if i not in labels]
        evaluate.show(sorted(ids))   # the order of the list would show which ones are random
        print("%d files to read. Add them to %s." % (len(ids), evaluate.LABELS))
    else:
        out = report(name, evaluate.read_labels())
        path.with_name(path.stem + "-results.json").write_text(json.dumps(out, indent=1) + "\n")
        print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
