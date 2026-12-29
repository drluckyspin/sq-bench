"""Run every detector on every labelled copy. Parallel and resumable.

Output: results/<dataset>/detections.jsonl, one line per (id, copy, method).
Re-running skips anything already recorded; delete the file to start over.
"""
import argparse
import csv
import json
import os
import subprocess
import time
from multiprocessing import Pool

from . import detectors
from .config import RESULTS, ds_dir
from .progress import Progress, log

_SQ_BIN = None


def _init(sq_bin):
    global _SQ_BIN
    _SQ_BIN = sq_bin


def _work(task):
    row, methods = task
    out = []
    for m in methods:
        t0 = time.perf_counter()
        if m == "sq":
            pred, err = detectors.detect_sq(row["path"], _SQ_BIN)
        elif m == "duckdb":
            pred, err = detectors.detect_duckdb(row["path"])
        else:
            pred, err = detectors.detect_python(row["path"])
        ms = (time.perf_counter() - t0) * 1000
        out.append(dict(id=row["id"], copy=row["copy"], method=m,
                        pred=None if pred is None else int(pred), error=err, ms=round(ms, 2)))
    return out


def versions(sq_bin):
    import duckdb
    import platform
    sqv = subprocess.run([sq_bin, "version"], capture_output=True, text=True).stdout.strip()
    return dict(sq=sqv, sq_bin=sq_bin, duckdb=duckdb.__version__,
                python=platform.python_version(), platform=platform.platform())


def run(dataset, sq_bin, jobs, methods):
    pairs = ds_dir(dataset) / "pairs.csv"
    if not pairs.exists():
        log("[%s] no pairs.csv, skipping" % dataset)
        return
    out_dir = RESULTS / dataset
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "detections.jsonl"

    done = set()
    if out_path.exists():
        with open(out_path) as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                    done.add((r["id"], r["copy"], r["method"]))
                except ValueError:
                    pass
    with open(pairs, newline="") as fh:
        rows = list(csv.DictReader(fh))
    tasks = []
    for r in rows:
        todo = [m for m in methods if (r["id"], r["copy"], m) not in done]
        if todo:
            tasks.append((r, todo))
    log("[%s] %d copies, %d need work, methods=%s, jobs=%d"
        % (dataset, len(rows), len(tasks), ",".join(methods), jobs))
    if not tasks:
        return
    progress = Progress(dataset, len(tasks), "copies")
    with open(out_path, "a") as fo, Pool(jobs, initializer=_init, initargs=(sq_bin,)) as pool:
        for res in pool.imap_unordered(_work, tasks, chunksize=8):
            for r in res:
                fo.write(json.dumps(r) + "\n")
                if r["error"] == "timeout":
                    log("[%s] TIMEOUT %s: %s (%s)" % (dataset, r["method"], r["id"], r["copy"]))
                if r["error"]:
                    progress.count("%s %s" % (r["method"], "timeouts" if r["error"] == "timeout"
                                              else "errors"))
            if progress.advance():
                fo.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sq", required=True, help="path to sq binary")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--methods", default=",".join(detectors.METHODS))
    ap.add_argument("datasets", nargs="*", default=["wiki", "datagov"])
    args = ap.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    vers = versions(args.sq)
    log("Versions: %s" % json.dumps(vers))
    with open(RESULTS / "versions.json", "w") as fh:
        json.dump(vers, fh, indent=2)
    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    for ds in args.datasets:
        run(ds, args.sq, args.jobs, methods)


if __name__ == "__main__":
    main()
