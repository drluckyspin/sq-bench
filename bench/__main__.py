"""The benchmark's command line. The Makefile calls this; see `make help`."""
import argparse
import contextlib
import fcntl
import gzip
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import compare, fetch_sq, run_detect
from .config import ALL_DATASETS, DATA, DEFAULTS, ROOT, SETTINGS, choices, repo_path, setting
from .progress import duration, log

STEPS = {
    "selftest": ["Selftest"],
    "fetch": ["Fetching", "Building labeled pairs"],
    "score": ["Scoring"],
    "run": ["Selftest", "Fetching", "Building labeled pairs", "Running detectors", "Scoring"],
}
MODULES = {"Selftest": "selftest", "Building labeled pairs": "make_pairs",
           "Running detectors": "run_detect", "Scoring": "score"}


def run_dir(sq_version):
    if setting("BENCH_RESULTS"):
        return repo_path(setting("BENCH_RESULTS"))
    name = re.sub(r"[^\w.+-]", "_", sq_version)
    if os.environ.get("BENCH_PROFILE"):
        name += "-" + os.environ["BENCH_PROFILE"]
    return ROOT / "runs" / name


def plan(command, datasets):
    """[(title, module)]"""
    out = []
    for title in STEPS[command]:
        if title == "Fetching":
            out += [("Fetching %s" % ds, "fetch_" + ds) for ds in datasets]
        else:
            out.append((title, MODULES[title]))
    return out


@contextlib.contextmanager
def lock(directory, name):
    """Only one run at a time may use a directory, because they'd overwrite each other's files.

    name is the setting that picks another directory. Yields the lock's file descriptor. Steps inherit
    it, so that the lock lasts until they've stopped, even if this process is killed.
    """
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / ".lock", "w") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("ERROR: another run is using %s. Wait for it to finish, or set %s to another directory."
                     % (directory, name))
        yield fh.fileno()


def run_steps(command, sq_bin, sq_version):
    results = run_dir(sq_version)
    with contextlib.ExitStack() as locks:
        fds = []
        if "Running detectors" in STEPS[command]:
            fds.append(locks.enter_context(lock(results, "BENCH_RESULTS")))
            # Before the downloads, which can take hours.
            run_detect.check_same_tools(results, run_detect.versions(sq_bin))
        if "Fetching" in STEPS[command]:
            fds.append(locks.enter_context(lock(DATA, "BENCH_DATA")))
        return run_steps_locked(command, sq_bin, sq_version, results, fds)


def run_steps_locked(command, sq_bin, sq_version, results, fds):
    datasets = choices("DATASETS", ALL_DATASETS)
    results.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, SQ_BIN=str(sq_bin), BENCH_RESULTS=str(results))
    steps = plan(command, datasets)
    start = time.monotonic()
    with open(results / "run.log", "a", encoding="utf-8") as logfile:
        def say(line):
            print(line, flush=True)
            logfile.write(line + "\n")
            logfile.flush()

        def stamp(msg):
            say("%s  %s" % (time.strftime("%Y-%m-%d %H:%M:%S%z"), msg))

        stamp("sq %s, results in %s" % (sq_version, results))
        for i, (title, module) in enumerate(steps, 1):
            say("")
            stamp("==> Step %d/%d: %s" % (i, len(steps), title))
            began = time.monotonic()
            p = subprocess.Popen([sys.executable, "-u", "-m", "bench." + module], cwd=ROOT, env=env,
                                 text=True, errors="replace", pass_fds=fds,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            try:
                for line in p.stdout:
                    say(line.rstrip("\n"))
                rc = p.wait()
            except KeyboardInterrupt:
                p.wait()
                stamp("Interrupted in step %d/%d: %s. Run it again to resume." % (i, len(steps), title))
                return 130
            took = duration(time.monotonic() - began)
            if rc != 0:
                stamp("FAILED (exit %d) in step %d/%d: %s, after %s" % (rc, i, len(steps), title, took))
                return 1
            stamp("Finished step %d/%d in %s" % (i, len(steps), took))
        say("")
        stamp("Done in %s" % duration(time.monotonic() - start))
        if (results / "REPORT.md").exists():
            stamp("Report: %s" % (results / "REPORT.md"))
    return 0


def snapshot(sq_version):
    """Copy a finished run to results-<version>/, ready to commit."""
    src = run_dir(sq_version)
    dest = ROOT / ("results-" + src.name)
    if not (src / "REPORT.md").exists() or not any(src.glob("*/detections.jsonl")):
        sys.exit("ERROR: no finished run in %s. For a quick run, add BENCH_PROFILE=quick." % src)
    if dest.exists():
        sys.exit("ERROR: %s already exists" % dest)
    with lock(src, "BENCH_RESULTS"):   # not while a run is still writing to it
        part = dest.with_name(dest.name + ".part")   # renamed once it's complete
        if part.exists():
            shutil.rmtree(part)
        part.mkdir()
        for f in sorted(src.rglob("*")):
            rel = f.relative_to(src)
            if f.is_dir():
                (part / rel).mkdir(exist_ok=True)
            elif f.name in ("pairs.csv", ".lock"):
                continue   # pairs.csv is large, and `make fetch` rebuilds it
            elif f.name == "detections.jsonl":
                # mtime=0, so that the same results always give the same bytes.
                with open(f, "rb") as fi, open(part / (str(rel) + ".gz"), "wb") as fo, \
                        gzip.GzipFile("", "wb", 9, fo, mtime=0) as gz:
                    shutil.copyfileobj(fi, gz)
            else:
                shutil.copyfile(f, part / rel)
        part.rename(dest)
    log("Wrote %s. Add a NOTES.md, then commit it." % dest)


def config_table(settings, defaults, color):
    """Every setting, its value and its source. Values that differ from the pinned default stand out."""
    # The colors in scripts/log.bash.
    blue, white, yellow, dim, reset = ("\033[94m", "\033[97m", "\033[93m", "\033[2m", "\033[0m") if color \
        else ("",) * 5
    lines, changed = [], False
    for name, (value, source) in settings.items():
        differs = value != defaults[name]
        changed = changed or differs
        style = yellow if differs else white if value else dim
        lines.append("   %s%-15s%s %s%-34s%s %s%s%s" % (blue, name, reset, style, value or "(blank)", reset,
                                                       yellow if differs else dim, source, reset))
    if changed and color:
        lines += ["", "   %sYellow: not the default in config/bench.env%s" % (dim, reset)]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(prog="python -m bench", description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    for name in (*STEPS, "snapshot", "config"):
        sub.add_parser(name)
    sub.add_parser("sq").add_argument("--no-download", action="store_true")
    cmp_args = sub.add_parser("compare")
    cmp_args.add_argument("base", type=Path)
    cmp_args.add_argument("new", type=Path, nargs="?", help="default: the current run")
    args = ap.parse_args()

    if args.command == "config":
        print(config_table(SETTINGS, DEFAULTS, color=sys.stdout.isatty() and "NO_COLOR" not in os.environ))
        return 0
    if args.command == "compare" and args.new:
        return compare.main(args.base, args.new)

    sq_bin = fetch_sq.locate(may_download=not getattr(args, "no_download", False))
    sq_version = fetch_sq.version_of(sq_bin)
    if args.command == "sq":
        print("sq %s (%s)" % (sq_version, os.path.relpath(sq_bin, ROOT)))
        return 0
    if args.command == "compare":
        return compare.main(args.base, run_dir(sq_version))
    if args.command == "snapshot":
        snapshot(sq_version)
        return 0
    return run_steps(args.command, sq_bin, sq_version)


if __name__ == "__main__":
    sys.exit(main())
