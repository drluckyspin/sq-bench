"""Run every detector on every labeled copy. Parallel and resumable.

Output: <BENCH_RESULTS>/<dataset>/detections.jsonl, one line per (id, copy, method).
Re-running skips anything already recorded, but only if the tools are the same ones; see
check_same_tools().
"""
import csv
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from multiprocessing import Pool

from . import detectors
from .config import (
    ALL_DATASETS,
    ALL_METHODS,
    DATA,
    RESULTS,
    ROOT,
    SETTINGS,
    choices,
    ds_dir,
    number,
    repo_path,
    setting,
)
from .fetch_sq import version_of
from .progress import Progress, log

_SQ_BIN = None
ANSWER_SETTINGS = ("DATAGOV_SAMPLE", "SQ_TIMEOUT")


def _init(sq_bin, tmp):
    global _SQ_BIN
    _SQ_BIN = sq_bin
    detectors._SQ_CONFIG_DIR = tempfile.mkdtemp(dir=tmp)


def _work(task):
    row, methods = task
    path = DATA / row["path"]
    out = []
    for m in methods:
        t0 = time.perf_counter()
        if m == "sq":
            pred, err = detectors.detect_sq(path, _SQ_BIN)
        elif m == "duckdb":
            pred, err = detectors.detect_duckdb(path)
        else:
            pred, err = detectors.detect_python(path)
        ms = (time.perf_counter() - t0) * 1000
        out.append(dict(id=row["id"], copy=row["copy"], method=m,
                        pred=None if pred is None else int(pred), error=err, ms=round(ms, 2)))
    return out


def versions(sq_bin):
    import duckdb
    try:
        git = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True,
                             text=True).stdout.strip()
    except OSError:   # no git, such as in a container
        git = ""
    return dict(sq=version_of(sq_bin), sq_sha256=hashlib.sha256(sq_bin.read_bytes()).hexdigest(),
                duckdb=duckdb.__version__, python=platform.python_version(), platform=platform.platform(),
                harness=git or "unknown",
                settings={k: SETTINGS[k][0] for k in ("DATASETS", "METHODS", "WIKI_LIMIT", "DATAGOV_N",
                                                      "DATAGOV_SAMPLE", "SQ_TIMEOUT")})


def check_same_tools(results, now):
    """Resuming with a different tool would mix two tools' answers in one report, so refuse to."""
    if not any(results.glob("*/detections.jsonl")):
        return
    path = results / "versions.json"
    before = json.loads(path.read_text()) if path.exists() else {}
    # A shorter list of files would replace the longer one, and drop files from the report. 0 is all.
    for k in ("WIKI_LIMIT", "DATAGOV_N"):
        old, new = (v.get("settings", {}).get(k, "") for v in (before, now))
        if old.isdigit() and new.isdigit() and (int(new) or math.inf) < (int(old) or math.inf):
            sys.exit("ERROR: %s was made with %s=%s, so it can't be resumed with %s. Set BENCH_RESULTS to a "
                     "new directory." % (results, k, old, new))
    # These settings change answers too. The others only add files or tools.
    before, now = ({**v, **{k: v.get("settings", {}).get(k) for k in ANSWER_SETTINGS}} for v in (before, now))
    diff = ["%s was %s, now %s" % (k, before.get(k, "not recorded"), now[k])
            for k in ("sq", "sq_sha256", "duckdb", "python", *ANSWER_SETTINGS) if before.get(k) != now[k]]
    if diff:
        sys.exit("ERROR: %s has results from different tools or settings:\n  %s\nDelete it to start over, or "
                 "set BENCH_RESULTS to a new directory." % (results, "\n  ".join(diff)))


def run(dataset, sq_bin, jobs, methods):
    pairs = ds_dir(dataset) / "pairs.csv"
    if not pairs.exists():
        sys.exit("ERROR: no %s. Run `make fetch`." % pairs)
    out_dir = RESULTS / dataset
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "detections.jsonl"
    # Keep what this run tested. The next fetch, such as `make run-quick`, replaces it in the data directory.
    for name in ("pairs.csv", "fetch_log.csv"):   # fetch_log.csv is only for Data.gov; compare.py reads it
        if (ds_dir(dataset) / name).exists():
            shutil.copyfile(ds_dir(dataset) / name, out_dir / name)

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
    with tempfile.TemporaryDirectory(prefix="sqbench-") as tmp, open(out_path, "a") as fo, \
            Pool(jobs, initializer=_init, initargs=(sq_bin, tmp)) as pool:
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
    if not setting("SQ_BIN"):
        sys.exit("ERROR: SQ_BIN isn't set. Use `make run-full`, which finds sq first.")
    sq_bin = repo_path(setting("SQ_BIN"))
    RESULTS.mkdir(parents=True, exist_ok=True)
    now = versions(sq_bin)
    check_same_tools(RESULTS, now)
    log("Versions: %s" % json.dumps(now))
    (RESULTS / "versions.json").write_text(json.dumps(now, indent=2) + "\n")
    methods = choices("METHODS", ALL_METHODS)
    for ds in choices("DATASETS", ALL_DATASETS):
        run(ds, sq_bin, max(1, number("JOBS", os.cpu_count() or 4)), methods)


if __name__ == "__main__":
    main()
