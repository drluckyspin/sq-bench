"""Build the labelled evaluation set, exactly as the paper describes:

"For each dataset, we created two copies of the CSV files: one with the original header row,
and one where we removed the first three rows, simulating a case where the header row is missing."

- with_header copy  = the original file (truth = 1), referenced in place (no copy, saves disk)
- no_header copy    = original minus its first 3 CSV records (truth = 0), written to pairs/

Records are split CSV-aware (quoted multi-line fields are not cut). Original bytes are kept.
Also computes an 'all_string' flag per file (no numeric cell in the first 20 data rows), which is
the slice where the paper says type-based sniffers struggle.
"""
import argparse
import csv
import hashlib
import io
import sys

from .config import MIN_RECORDS, ROWS_REMOVED_FOR_NO_HEADER, ds_dir
from .progress import Progress, log

csv.field_size_limit(min(sys.maxsize, 2 ** 31 - 1))


def split_records(text):
    """Return (lines, ends) where ends[k] = number of physical lines consumed by records 0..k.
    Blank lines are not counted as records."""
    lines = list(io.StringIO(text, newline=""))
    consumed = [0]

    def gen():
        for ln in lines:
            consumed[0] += 1
            yield ln

    ends, records = [], []
    for rec in csv.reader(gen()):
        if not rec or all(c == "" for c in rec):
            continue
        ends.append(consumed[0])
        if len(records) < 25:
            records.append(rec)
    return lines, ends, records


def is_number(s):
    s = s.strip().replace(",", "")
    if not s:
        return False
    try:
        float(s)
        return True
    except ValueError:
        return False


def all_string(data_rows):
    cells = [c for r in data_rows for c in r if c.strip()]
    return bool(cells) and not any(is_number(c) for c in cells)


def process(dataset):
    d = ds_dir(dataset)
    man = d / "manifest.csv"
    if not man.exists():
        log("[%s] no manifest, skipping" % dataset)
        return
    out = d / "pairs"
    out.mkdir(exist_ok=True)
    rows, skipped = [], {}
    with open(man, newline="") as fh:
        entries = list(csv.DictReader(fh))
    log("[%s] building labelled copies from %d files" % (dataset, len(entries)))
    progress = Progress(dataset, len(entries))
    for e in entries:
        progress.advance()
        try:
            text = open(e["path"], encoding="utf-8-sig", newline="").read()
            lines, ends, recs = split_records(text)
        except (UnicodeDecodeError, csv.Error, OSError) as ex:
            skipped[type(ex).__name__] = skipped.get(type(ex).__name__, 0) + 1
            continue
        if len(ends) < MIN_RECORDS:
            skipped["too_few_rows"] = skipped.get("too_few_rows", 0) + 1
            continue
        cut = ends[ROWS_REMOVED_FOR_NO_HEADER - 1]
        stripped = "".join(lines[cut:])
        name = e["id"] + ".noheader.csv"
        if len(name.encode()) > 255:   # filesystem limit; the id in pairs.csv stays unchanged
            name = e["id"][:150] + "-" + hashlib.sha1(e["id"].encode()).hexdigest() + ".noheader.csv"
        nh_path = out / name
        with open(nh_path, "w", encoding="utf-8", newline="") as fo:
            fo.write(stripped)
        feats = dict(all_string=int(all_string(recs[1:21])), n_cols=len(recs[0]),
                     n_records=len(ends))
        rows.append(dict(id=e["id"], copy="with_header", truth=1, path=e["path"], **feats))
        rows.append(dict(id=e["id"], copy="no_header", truth=0, path=str(nh_path), **feats))
    with open(d / "pairs.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "copy", "truth", "path", "all_string",
                                           "n_cols", "n_records"])
        w.writeheader()
        w.writerows(rows)
    log("[%s] files: %d usable, skipped: %s -> %d labelled copies"
        % (dataset, len(rows) // 2, skipped or "none", len(rows)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("datasets", nargs="*", default=["wiki", "datagov"])
    args = ap.parse_args()
    for ds in args.datasets:
        process(ds)


if __name__ == "__main__":
    main()
