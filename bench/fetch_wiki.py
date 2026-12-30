"""Download WikiDBs-10k (Zenodo record 8227452), extract it, and write a manifest of CSV tables.

Paper: "We use the 10k version of the dataset ... removed files with fewer than three rows,
which resulted in a total of 42 472 CSV files."
"""
import csv
import hashlib
import random
import sys
import zipfile

import requests

from .config import SEED, data_rel, ds_dir, number
from .progress import Progress, log

URL = "https://zenodo.org/records/8227452/files/wikidbs_10k.zip?download=1"
SIZE = 590589131
SHA256 = "454b77180b9dbb3dea1a3ac322475963fb825c995a1b103ef6dd780cb87e6751"
TABLES = 42472   # the paper's number too


def sha256sum(path):
    with open(path, "rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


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
    limit = number("WIKI_LIMIT")
    d = ds_dir("wiki")
    zpath = d / "wikidbs_10k.zip"
    download(URL, zpath, SIZE)
    got = sha256sum(zpath)
    if got != SHA256:
        zpath.unlink()
        sys.exit("ERROR: wrong sha256 (got %s, expected %s). Deleted it; run again." % (got, SHA256))
    log("Checksum OK")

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
    if len(csvs) != TABLES:
        sys.exit("ERROR: expected %d tables. Delete %s and run again." % (TABLES, raw))
    if limit and limit < len(csvs):
        csvs = sorted(random.Random(SEED).sample(csvs, limit))
        log("Sampled %d (WIKI_LIMIT)" % len(csvs))

    with open(d / "manifest.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "path"])
        for p in csvs:
            rel = str(p.relative_to(raw))
            w.writerow([rel.replace("/", "__"), data_rel(p)])
    log("Wrote %s" % (d / "manifest.csv"))


if __name__ == "__main__":
    main()
