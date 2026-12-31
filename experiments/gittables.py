"""GitTables, for testing on files that no rule or model was made with.

Run it with .venv-headerlab/bin/python, which `make run-header-training` creates:

    experiments/gittables.py fetch [LIST]             # download the files, and check their checksums
    experiments/gittables.py draw SEED LIST [OLD...]  # pick files for a new test
    experiments/gittables.py draw-larger SEED LIST [OLD...]  # the same, from the larger topics

LIST is a CSV file. The published one is samples/gittables-2026-12.csv, and SEED can be any text. draw leaves
out the published files and those in the OLD lists. With the published list's own seed, and no OLD lists, it
picks that list again.

GitTables 1M has CSV files from GitHub repositories with an open license, sorted by topic. It's CC0:
https://zenodo.org/records/6515973. The sample is from the topics with archives of up to 60 MB, because
the other 25 topics are 90% of the 7 GB. draw-larger uses the 13 of those that have up to 250 MB, and
leaves out the files in the OLD lists.
"""
import csv
import hashlib
import io
import os
import re
import shlex
import sys
import time
import zipfile
from pathlib import Path

import requests
from paths import LAB_DATA as DATA
from paths import ROOT
from trim import trim, write

SAMPLE = ROOT / "experiments/samples/gittables-2026-12.csv"
RECORD = "https://zenodo.org/api/records/6515973"
FILE = "https://zenodo.org/records/6515973/files/%s?download=1"
SUFFIX = "_csv_licensed.zip"

# evaluate.py's exit status when files need a label, so that make can end with a warning, not an error.
NEEDS_LABELS = 3
SEED = "sq-bench-gittables-2026-12"
MAX_ZIP = 60_100_000
LARGER_ZIP = 250_000_000
MAX_FILES = 5000
MAX_PER_TOPIC = 400
# The most files with the same first row, with the same name apart from its numbers, and with the same kinds
# of values in their first three rows. Without the last, hundreds are from a few sets, such as reviews of
# schools, that are all alike.
MAX_ALIKE = dict(row=2, name=2, kinds=5)


def archives():
    """[(topic, size, md5)]"""
    r = requests.get(RECORD, timeout=60)
    r.raise_for_status()
    return [(f["key"].removesuffix(SUFFIX), f["size"], f["checksum"].removeprefix("md5:"))
            for f in r.json()["files"] if f["size"] > 1000]


def archive_path(topic):
    return DATA / "gittables" / (topic + SUFFIX)


def have_archive(path):
    """True when path is the zip itself. A Git LFS pointer is a small text file, and that is not the zip."""
    if not path.exists():
        return False
    with open(path, "rb") as fh:
        return fh.read(4) == b"PK\x03\x04"


def download(topic, md5):
    path = archive_path(topic)
    if have_archive(path):
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    for attempt in range(6):
        try:
            with requests.get(FILE % path.name, timeout=60, stream=True) as r:
                r.raise_for_status()
                digest = hashlib.md5()
                with open(part, "wb") as fh:
                    for chunk in r.iter_content(1 << 20):
                        digest.update(chunk)
                        fh.write(chunk)
            if digest.hexdigest() != md5:
                sys.exit("ERROR: %s doesn't have the checksum that Zenodo gives" % path.name)
            part.rename(path)
            print("Downloaded %s, %.1f MB" % (path.name, path.stat().st_size / 1e6), flush=True)
            return path
        except requests.RequestException as ex:
            print("%s: %s. Trying again." % (path.name, ex), flush=True)
            time.sleep(10 * 2 ** attempt)
    sys.exit("ERROR: could not download %s" % path.name)


def usable(raw):
    """The first three rows, if this is a comma-separated table with two or more columns, or None."""
    try:
        text = raw.decode("utf-8-sig")
        trimmed = trim(io.StringIO(text, newline=""))
        rows = [r for r in csv.reader(io.StringIO(trimmed[0], newline="")) if r] if trimmed else []
    except (UnicodeDecodeError, csv.Error):
        return None
    if not rows or len(rows[0]) < 2 or len({len(r) for r in rows}) > 1:
        return None
    return rows[:3]


def kind(value):
    value = value.strip()
    if not value:
        return "blank"
    if not any(c.isalpha() for c in value):
        return "number"
    if any(c.isdigit() for c in value):
        return "mixed"
    return "text" if " " in value else "word"


def name_pattern(name):
    name = re.sub(r"(_\d+)?\.csv$", "", name.lower())
    return re.sub(r"\d+", "#", name)


def read_list(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def dataset(sample):
    """The name of a list's files in the data folder. Each list has its own, so they can't get mixed up."""
    return "gittables" if sample.resolve() == SAMPLE.resolve() else "gittables-" + sample.stem


def needs_labels(count, labels, published):
    """What to say when files that the candidates disagree on have no label.

    published is False for a list from `draw`, which starts without labels.
    """
    data = os.environ.get("BENCH_DATA")   # as in `make run-header-training BENCH_DATA=data-2`
    lab = ("BENCH_DATA=%s " % shlex.quote(data) if data else "") + \
        ".venv-headerlab/bin/python experiments/evaluate.py"
    arg = "" if published else " LIST"
    lines = ["Files that need a label before the results can be written: %d." % count, ""]
    if published:
        lines += ["This usually means that Data.gov files have changed since the models were committed. The",
                  "models then come out a little different, and disagree on files that nobody has read.",
                  "results.json and tables.md haven't changed.", "",
                  "If you just ran `make run-header-training`, it saved the models that it retrained.",
                  "To discard them and keep the published results:",
                  # Not sq.json, which only train_sq.py writes
                  "  git restore experiments/results/crossval.json experiments/models "
                  "':!experiments/models/sq.json'",
                  "",
                  "Or finish this run:"]
    else:
        lines += ["To finish:"]
    return "\n".join(lines + [
        "  1. List the files:  %s unread%s" % (lab, arg),
        "  2. Label each one header, data or unclear in %s" % os.path.relpath(labels, ROOT),
        "  3. Write the results:  %s report%s" % (lab, arg)])


def draw(seed, out, *old, smallest=0, largest=MAX_ZIP, most=None):
    if out.exists():
        sys.exit("ERROR: %s exists. Pick another name." % out)
    picked, alike = [], {}
    # A new test needs files that no rule or model has been judged on.
    old = old if seed == SEED else (SAMPLE, *old)
    seen = {r["sha256"] for path in old for r in read_list(path)}
    for topic, size, md5 in sorted(archives()):
        if not smallest < size <= largest:
            continue
        with zipfile.ZipFile(download(topic, md5)) as zf:
            names = sorted((n for n in zf.namelist() if n.endswith(".csv")),
                           key=lambda n: hashlib.sha256(("%s/%s/%s" % (seed, topic, n)).encode()).digest())
            taken = 0
            for name in names:
                raw = zf.read(name)
                sha = hashlib.sha256(raw).hexdigest()
                rows = usable(raw)
                if rows is None or sha in seen:
                    continue
                keys = [("row", tuple(c.strip().lower() for c in rows[0])),
                        ("name", name_pattern(name), len(rows[0])),
                        ("kinds", len(rows[0]), *(kind(c) for row in rows for c in row[:12]))]
                if any(alike.get(k, 0) >= MAX_ALIKE[k[0]] for k in keys):
                    continue
                for k in keys:
                    alike[k] = alike.get(k, 0) + 1
                seen.add(sha)
                picked.append(dict(topic=topic, name=name, sha256=sha))
                taken += 1
                if taken == MAX_PER_TOPIC:
                    break
            print("%s: took %d of %d" % (topic, taken, len(names)), flush=True)
    picked.sort(key=lambda r: hashlib.sha256((seed + r["sha256"]).encode()).digest())
    picked = picked[:most or MAX_FILES]   # in random order, so any part of the list is a random sample too
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, ["topic", "name", "sha256"], lineterminator="\n")
        w.writeheader()
        w.writerows(picked)
    print("Wrote %s, %d files" % (out, len(picked)))


def files(sample):
    rows = read_list(sample)
    topics = sorted({r["topic"] for r in rows})
    missing = [t for t in topics if not have_archive(archive_path(t))]
    if missing:   # if not, there's no need to ask Zenodo
        md5s = {topic: md5 for topic, _, md5 in archives()}
        for t in missing:
            download(t, md5s[t])
    zips = {t: zipfile.ZipFile(archive_path(t)) for t in topics}
    for r in rows:
        raw = zips[r["topic"]].read(r["name"])
        if hashlib.sha256(raw).hexdigest() != r["sha256"]:
            sys.exit("ERROR: %(topic)s/%(name)s isn't the file that was sampled" % r)
        yield "%(topic)s/%(name)s" % r, r["topic"], io.StringIO(raw.decode("utf-8-sig"), newline="")


def main():
    command, *args = sys.argv[1:] or [""]
    if command == "draw" and len(args) >= 2:
        draw(args[0], *map(Path, args[1:]))
    elif command == "draw-larger" and len(args) >= 2:
        draw(args[0], *map(Path, args[1:]), smallest=MAX_ZIP, largest=LARGER_ZIP, most=2500)
    elif command == "fetch" and len(args) < 2:
        sample = Path(args[0]) if args else SAMPLE
        write(DATA / (dataset(sample) + ".jsonl.gz"), files(sample))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
