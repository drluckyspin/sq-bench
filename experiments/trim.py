"""Keep only the start of each CSV file, as one line of JSON per file.

sq looks at the first 256 rows, so the files' first 260 are enough for both copies, and small enough to
run hundreds of experiments on. "cut" is where the copy without a header starts, after three rows.
"""
import csv
import gzip
import json
import sys
from urllib.parse import urlsplit

from paths import BENCH_DATA, LAB_DATA, PUBLISHED, ROOT

csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))
ROWS = 260
ROWS_CUT = 3   # as bench/make_pairs.py and the paper do
MIN_ROWS = 4
MIN_SHARE = dict(wiki=1, datagov=0.5)   # of the published files, to train and test on


def trim(lines):
    """The first ROWS records and the byte offset after ROWS_CUT, or None if there are too few."""
    kept, records, cut = [], 0, 0

    def gen():
        for line in lines:
            kept.append(line)
            yield line

    for record in csv.reader(gen()):
        if not record or all(c == "" for c in record):
            continue
        records += 1
        if records == ROWS_CUT:
            cut = len("".join(kept).encode())
        if records == ROWS:
            break
    return None if records < MIN_ROWS else ("".join(kept), cut)


def write(path, samples):
    """samples yields (id, group, lines). The group is what training keeps together."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    n = skipped = 0
    with open(part, "wb") as raw, gzip.GzipFile("", "wb", 6, raw, mtime=0) as fh:
        for sid, group, lines in samples:
            try:
                trimmed = trim(lines)
            except (UnicodeDecodeError, csv.Error):
                trimmed = None
            if trimmed is None:
                skipped += 1
                continue
            text, cut = trimmed
            line = json.dumps(dict(id=sid, group=group, cut=cut, text=text), ensure_ascii=False)
            fh.write((line + "\n").encode())
            n += 1
    part.rename(path)
    print("%s: %d files%s" % (path, n, ", %d skipped" % skipped if skipped else ""), flush=True)


def published_files(dataset):
    with gzip.open(PUBLISHED / dataset / "detections.jsonl.gz", "rt", encoding="utf-8") as fh:
        return {json.loads(line)["id"] for line in fh}


def benchmark_files(dataset):
    """The files that the benchmark uses. Data.gov's are grouped by the website that published them."""
    pairs = BENCH_DATA / dataset / "pairs.csv"
    if not pairs.exists():
        sys.exit("ERROR: no %s. Run `make fetch`." % pairs)
    with open(pairs, newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r["copy"] == "with_header"]
    # `make run-quick` leaves only a few files here, and training on those would replace the real models. Some
    # Data.gov files are always missing, because they disappear.
    want = published_files(dataset)
    have = len(want & {r["id"] for r in rows})
    if have < MIN_SHARE[dataset] * len(want):
        sys.exit("ERROR: %s has only %d of the %d files. Run `make fetch`." % (pairs, have, len(want)))
    groups = {}
    if dataset == "datagov":
        with open(ROOT / "samples/datagov-2026-12.csv", newline="") as fh:
            groups = {r["id"]: urlsplit(r["url"]).hostname or "" for r in csv.DictReader(fh)}
    for r in rows:
        with open(BENCH_DATA / r["path"], encoding="utf-8-sig", newline="") as src:
            yield r["id"], groups.get(r["id"], ""), src


def main():
    for dataset in sys.argv[1:]:
        write(LAB_DATA / (dataset + ".jsonl.gz"), benchmark_files(dataset))


if __name__ == "__main__":
    main()
