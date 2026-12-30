"""Randomly sample CSV datasets from the Data.gov catalog and download one CSV each.

Paper: "We randomly picked 10 k datasets from the portal and then filtered out invalid downloads
(some links were broken), files with fewer than three rows, files with invalid encodings, and
non-CSV formats (e.g., HTML, JSON). After these cleaning steps a total of 7943 CSV files remained."

The paper's exact sample is NOT published. samples/datagov-2026-12.csv is ours: a seeded random
sample drawn in December 2026, with the outcome and SHA-256 of each download. By default this
downloads the files that were usable then, so that everyone tests the same ones. Data.gov files
change and disappear, so it also says how many no longer match.

DATAGOV_SAMPLE=fresh draws a new sample instead.
Data.gov retired its CKAN API in 2026. The replacement search API has no format filter, so this
lists the whole catalog once, keeps datasets that declare a CSV distribution (cached in frame.csv),
and draws a simple random sample from that list.
Downloads are capped at DATAGOV_MAX_BYTES and trimmed to the last newline (header detection
only needs the head of the file; DuckDB samples 20,480 rows by default).

Resumable: re-running skips packages already attempted (see fetch_log.csv), except those that failed
in a way that may pass, and pinned files logged as usable that aren't the pinned bytes on disk. Files
already logged as changed (*_changed) are kept, and not downloaded again.
"""
import codecs
import csv
import hashlib
import io
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from .config import DATAGOV_MAX_BYTES, MIN_RECORDS, SEED, data_rel, ds_dir, number, repo_path, setting
from .progress import Progress, log

CATALOG = "https://catalog.data.gov/api/v1/search"
csv.field_size_limit(2 ** 31 - 1)   # same as make_pairs; the 128 KB default rejects geometry columns

UA = {"User-Agent": "sq-header-bench/1.0 (research benchmark; header detection)"}
WORKERS = 16
OVERSHOOT = 64 * 1024   # how far past the cap a pinned file can end; see find_pinned
PAGE = 500   # per_page=1000 and sort=title return HTTP 500


def catalog_page(params):
    for attempt in range(6):
        try:
            r = requests.get(CATALOG, params=params, headers=UA, timeout=120)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            wait = 2 ** attempt
            log("Catalog error (%s), retry in %ds" % (e, wait))
            time.sleep(wait)
    sys.exit("ERROR: Data.gov catalog API unreachable at %s." % CATALOG)


def as_package(item):
    """DCAT record -> the {id, resources: [{format, url}]} shape csv_resource() reads."""
    res = []
    for dist in (item.get("dcat") or {}).get("distribution") or []:
        if isinstance(dist, dict):
            fmt = str(dist.get("format") or dist.get("mediaType") or "").strip().lower()
            fmt = "csv" if fmt.split(";")[0].strip() in ("csv", ".csv", "text/csv") else fmt
            res.append({"format": fmt, "url": dist.get("downloadURL") or dist.get("accessURL") or ""})
    return {"id": item["_sort"][-1], "resources": res}


def csv_resource(pkg):
    for res in pkg.get("resources", []):
        fmt = str(res.get("format", "")).strip().lower()
        url = str(res.get("url", ""))
        if fmt == "csv" or url.lower().split("?")[0].endswith(".csv"):
            if url.startswith("http"):
                return url
    return None


def csv_frame(path):
    """Every catalog dataset with a declared CSV distribution, as [(id, url)] sorted by id."""
    if path.exists():
        with open(path, newline="") as fh:
            return [(r["id"], r["url"]) for r in csv.DictReader(fh)]
    frame, seen, after, pages = {}, set(), None, 0
    while True:
        params = {"q": "", "sort": "last_harvested_date", "per_page": PAGE}
        if after:
            params["after"] = after
        doc = catalog_page(params)
        for item in doc["results"]:
            pkg = as_package(item)
            seen.add(pkg["id"])
            url = csv_resource(pkg)
            if url and any(r["format"] == "csv" for r in pkg["resources"]):
                frame[pkg["id"]] = url
        pages += 1
        if pages % 50 == 0:
            log("Catalog: listed %d datasets so far, %d with CSV" % (len(seen), len(frame)))
        after = doc.get("after")
        if not after or not doc["results"]:
            break
    log("Data.gov datasets listed: %d; with a CSV resource: %d" % (len(seen), len(frame)))
    rows = sorted(frame.items())
    tmp = path.with_suffix(".part")
    with open(tmp, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "url"])
        w.writerows(rows)
    tmp.rename(path)
    return rows


def sample_packages(n):
    picked = csv_frame(ds_dir("datagov") / "frame.csv")
    random.Random(SEED).shuffle(picked)
    return picked[:n]


def count_records(text, limit):
    n = 0
    try:
        for rec in csv.reader(io.StringIO(text, newline="")):
            if rec:
                n += 1
                if n >= limit:
                    break
    except csv.Error:
        return -1
    return n


def drop_partial_record(text):
    """The byte cap can cut inside a quoted multi-line field; return text without that last record."""
    lines = io.StringIO(text, newline="")
    seen = [0]

    def gen():
        for ln in lines:
            seen[0] += len(ln)
            yield ln

    end = 0
    try:
        for _ in csv.reader(gen(), strict=True):
            end = seen[0]
    except csv.Error as e:
        if "unexpected end of data" in str(e):
            return text[:end]
    return text


def find_pinned(body, start, want_sha256):
    """The part of body that has the pinned hash, or None. It ends at start or at a later newline.

    The pinned sample was drawn by code that stopped at the first network chunk to reach the cap, so
    those files end up to one chunk past it, at a point that differs between downloads.
    """
    digest = hashlib.sha256(body[:start])
    end = start
    while digest.hexdigest() != want_sha256:
        newline = body.find(b"\n", end)
        if newline < 0:
            return None
        digest.update(body[end:newline + 1])
        end = newline + 1
    return body[:end]


def may_pass(status):
    """Is this a failure worth retrying, such as a network error?"""
    return status.startswith(("download_error", "http_5", "http_429"))


def is_pinned(path, want_sha256):
    return path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == want_sha256


def fetch_one(pkg_id, url, out_dir, want_sha256=""):
    try:
        with requests.get(url, stream=True, timeout=(15, 30), headers=UA, allow_redirects=True) as r:
            if r.status_code != 200:
                return pkg_id, url, "http_%d" % r.status_code
            buf = bytearray()
            for chunk in r.iter_content(1 << 16):
                buf.extend(chunk)
                if len(buf) >= DATAGOV_MAX_BYTES + OVERSHOOT:
                    break
    except Exception as e:  # noqa: BLE001
        return pkg_id, url, "download_error:%s" % type(e).__name__
    truncated = len(buf) >= DATAGOV_MAX_BYTES
    data = bytes(buf[:DATAGOV_MAX_BYTES])   # exactly, so that network chunk sizes don't matter
    if truncated:
        cut = data.rfind(b"\n")
        if cut <= 0:
            return pkg_id, url, "no_newline_in_cap"
        data = data[: cut + 1]
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return pkg_id, url, "invalid_encoding"
    status = "ok"
    if truncated:
        whole = drop_partial_record(text)
        status = "ok_truncated" if whole == text else "ok_truncated_midrecord"
        text = whole
    head = text.lstrip()[:200].lower()
    if not head:
        return pkg_id, url, "empty"
    if head[0] in "<{[" or head.startswith("%pdf") or "<html" in head:
        return pkg_id, url, "not_csv"
    if "\x00" in text:
        return pkg_id, url, "binary"
    n = count_records(text, MIN_RECORDS)
    if n < 0:
        return pkg_id, url, "csv_parse_error"
    if n < MIN_RECORDS:
        return pkg_id, url, "too_few_rows"
    path = out_dir / (pkg_id + ".csv")
    content = text.encode("utf-8")
    if want_sha256:
        body = bytes(buf).removeprefix(codecs.BOM_UTF8) if truncated else content
        pinned = find_pinned(body, len(content), want_sha256)
        if pinned is None:
            status += "_changed"
        else:
            content = pinned
    path.write_bytes(content)
    return pkg_id, url, status


def fresh_sample(d, n):
    path = d / "sample.csv"
    if path.exists():
        with open(path, newline="") as fh:
            picked = [(r["id"], r["url"]) for r in csv.DictReader(fh)]
        if len(picked) >= n:
            return picked[:n]
    picked = sample_packages(n)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "url"])
        w.writerows(picked)
    return picked


def pinned_sample(path, n):
    """The usable files among the first n rows: [(id, url)], and {id: sha256}."""
    if not path.exists():
        sys.exit("ERROR: DATAGOV_SAMPLE: no such file: %s" % path)
    with open(path, newline="") as fh:
        rows = [r for r in list(csv.DictReader(fh))[:n] if r["status"].startswith("ok")]
    return [(r["id"], r["url"]) for r in rows], {r["id"]: r["sha256"] for r in rows}


def main():
    n = number("DATAGOV_N")
    d = ds_dir("datagov")
    raw = d / "raw"
    raw.mkdir(exist_ok=True)
    log_path = d / "fetch_log.csv"

    done = {}
    if log_path.exists():
        with open(log_path, newline="") as fh:
            for row in csv.DictReader(fh):
                done[row["id"]] = row["status"]
    done = {i: s for i, s in done.items() if not may_pass(s)}

    if setting("DATAGOV_SAMPLE") == "fresh":
        picked, want = fresh_sample(d, n), {}
    else:
        picked, want = pinned_sample(repo_path(setting("DATAGOV_SAMPLE")), n)

    # Files from an earlier version, or from DATAGOV_SAMPLE=fresh, were never checked against the pins.
    claimed = [i for i in want if done.get(i, "").startswith("ok") and not done[i].endswith("_changed")]
    with ThreadPoolExecutor(WORKERS) as ex:
        same = ex.map(lambda i: is_pinned(raw / (i + ".csv"), want[i]), claimed)
        for i, ok in zip(claimed, same, strict=True):
            if not ok:
                del done[i]

    todo = [(i, u) for i, u in picked if i not in done]
    log("Downloading %d (already attempted: %d)" % (len(todo), len(picked) - len(todo)))
    new_log = not log_path.exists()
    with open(log_path, "a", newline="") as fh:
        w = csv.writer(fh)
        if new_log:
            w.writerow(["id", "url", "status"])
        progress = Progress("datagov download", len(todo))
        with ThreadPoolExecutor(WORKERS) as ex:
            futs = [ex.submit(fetch_one, i, u, raw, want.get(i, "")) for i, u in todo]
            for fut in as_completed(futs):
                pkg_id, url, status = fut.result()
                done[pkg_id] = status
                w.writerow([pkg_id, url, status])
                progress.count("usable" if status.startswith("ok") else "rejected")
                if progress.advance():
                    fh.flush()

    ok = [i for i, _ in picked if done.get(i, "").startswith("ok")]
    with open(d / "manifest.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "path"])
        for i in sorted(ok):
            w.writerow([i, data_rel(raw / (i + ".csv"))])
    stats = {}
    for i, _ in picked:
        s = done.get(i, "missing").split(":")[0]
        stats[s] = stats.get(s, 0) + 1
    log("Fetch status counts: %s" % dict(sorted(stats.items(), key=lambda kv: -kv[1])))
    if want:
        changed = sum(1 for i in ok if done[i].endswith("_changed"))
        log("Pinned sample: %d files, %d unchanged, %d changed since, %d no longer usable"
            % (len(picked), len(ok) - changed, changed, len(picked) - len(ok)))
    else:
        log("Usable CSV files: %d (paper had 7943 from 10k)" % len(ok))


if __name__ == "__main__":
    main()
