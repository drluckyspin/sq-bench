"""Download WikiDBs-10k (Zenodo record 8227452), extract it, and write a manifest of CSV tables.

Paper: "We use the 10k version of the dataset ... removed files with fewer than three rows,
which resulted in a total of 42 472 CSV files."
"""
import argparse
import csv
import hashlib
import random
import sys
import zipfile
from pathlib import Path

import requests

from .config import SEED, ds_dir
from .progress import Progress, log

ZENODO_RECORD = "8227452"
API = "https://zenodo.org/api/records/" + ZENODO_RECORD
WANTED = "wikidbs_10k.zip"


def pick_file(meta):
    files = meta.get("files") or []
    if isinstance(files, dict):  # InvenioRDM shape: {"entries": {key: {...}}}
        files = list((files.get("entries") or {}).values())
    for f in files:
        if f.get("key") == WANTED:
            return f
    zips = [f for f in files if str(f.get("key", "")).endswith(".zip")]
    if not zips:
        sys.exit("ERROR: no zip files in Zenodo record %s. Files: %s"
                 % (ZENODO_RECORD, [f.get("key") for f in files]))
    log("WARNING: %s not found; falling back to largest zip" % WANTED)
    return max(zips, key=lambda f: f.get("size", 0))


def md5sum(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest, expected_size):
    if dest.exists() and dest.stat().st_size == expected_size:
        log("Already downloaded: %s" % dest)
        return
    part = dest.with_suffix(dest.suffix + ".part")
    log("Downloading %s (%.0f MB) ..." % (url, expected_size / 1e6))
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        progress = Progress("wiki download", max(1, round(expected_size / 1e6)), "MB")
        done = 0
        with open(part, "wb") as out:
            for chunk in r.iter_content(1 << 20):
                out.write(chunk)
                done += len(chunk)
                progress.advance(round(done / 1e6) - progress.done)
    part.rename(dest)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="random sample of N tables (0 = all)")
    args = ap.parse_args()

    d = ds_dir("wiki")
    meta = requests.get(API, timeout=60).json()
    f = pick_file(meta)
    url = (f.get("links") or {}).get("self") or (f.get("links") or {}).get("content") or \
        "https://zenodo.org/records/%s/files/%s?download=1" % (ZENODO_RECORD, f["key"])
    zpath = d / f["key"]
    download(url, zpath, f.get("size", -1))

    checksum = f.get("checksum", "")
    if checksum.startswith("md5:"):
        got = md5sum(zpath)
        if got != checksum[4:]:
            zpath.unlink()
            sys.exit("ERROR: md5 mismatch (got %s, expected %s). Deleted; re-run." % (got, checksum))
        log("md5 OK")

    raw = d / "raw"
    marker = raw / ".extracted"
    if not marker.exists():
        log("Extracting %s" % zpath)
        with zipfile.ZipFile(zpath) as z:
            z.extractall(raw)
        marker.touch()

    # Each database has tables/ and a duplicate variant tables_with_ids/ (cells carry Wikidata IDs);
    # the archive root also holds an index, databases-info.csv. Only tables/ is the 42,472-table corpus.
    csvs = sorted(p for p in raw.rglob("*.csv")
                  if p.parent.name == "tables" and "__MACOSX" not in str(p))
    log("Found %d CSV files" % len(csvs))
    if args.limit and args.limit < len(csvs):
        csvs = sorted(random.Random(SEED).sample(csvs, args.limit))
        log("Sampled %d (--limit)" % len(csvs))

    with open(d / "manifest.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "path"])
        for p in csvs:
            rel = str(p.relative_to(raw))
            w.writerow([rel.replace("/", "__"), str(p)])
    log("Wrote %s" % (d / "manifest.csv"))


if __name__ == "__main__":
    main()
