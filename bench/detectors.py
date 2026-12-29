"""One function per system. Each returns (has_header: bool|None, error: str|None).

sq:      `sq inspect -j --ingest.driver csv --no-cache` with the file on stdin, under an EMPTY,
         private SQ_CONFIG (a personal `ingest.header` setting would otherwise override detection).
         When sq decides there is no header it names columns A, B, C, ... Z, AA, AB, ...
         So: has_header = (column names != that generated sequence).
duckdb:  SELECT HasHeader FROM sniff_csv(path)   (default sample_size = 20,480 rows, as in paper)
python:  csv.Sniffer().has_header(sample) on the first PY_SNIFFER_SAMPLE_BYTES, trimmed to a newline.
"""
import csv
import json
import os
import subprocess
import tempfile

from .config import PY_SNIFFER_SAMPLE_BYTES

_SQ_CONFIG_DIR = None
_DUCK = None


def excel_col(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _sq_env():
    global _SQ_CONFIG_DIR
    if _SQ_CONFIG_DIR is None:
        _SQ_CONFIG_DIR = tempfile.mkdtemp(prefix="sqbench-cfg-")
    env = dict(os.environ)
    env["SQ_CONFIG"] = _SQ_CONFIG_DIR
    return env


def detect_sq(path, sq_bin, timeout=60):
    try:
        with open(path, "rb") as fh:
            p = subprocess.run([sq_bin, "inspect", "-j", "--ingest.driver", "csv", "--no-cache"],
                               stdin=fh, capture_output=True, timeout=timeout, env=_sq_env())
    except subprocess.TimeoutExpired:
        return None, "timeout"
    if p.returncode != 0:
        msg = (p.stderr.decode("utf-8", "replace").strip().splitlines() or ["?"])[-1]
        return None, "exit%d:%s" % (p.returncode, msg[:150])
    try:
        doc = json.loads(p.stdout)
        cols = [c["name"] for c in doc["tables"][0]["columns"]]
    except Exception as e:  # noqa: BLE001
        return None, "bad_json:%s" % type(e).__name__
    generated = [excel_col(i) for i in range(len(cols))]
    return cols != generated, None


def detect_duckdb(path):
    global _DUCK
    import duckdb
    if _DUCK is None:
        _DUCK = duckdb.connect()
    try:
        row = _DUCK.execute("SELECT HasHeader FROM sniff_csv(?)", [str(path)]).fetchone()
        return bool(row[0]), None
    except Exception as e:  # noqa: BLE001
        return None, "%s:%s" % (type(e).__name__, str(e).splitlines()[0][:150] if str(e) else "")


def detect_python(path):
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            sample = fh.read(PY_SNIFFER_SAMPLE_BYTES)
            if len(sample) == PY_SNIFFER_SAMPLE_BYTES:
                cut = sample.rfind("\n")
                if cut > 0:
                    sample = sample[: cut + 1]
        return bool(csv.Sniffer().has_header(sample)), None
    except Exception as e:  # noqa: BLE001
        return None, "%s:%s" % (type(e).__name__, str(e)[:150])


METHODS = ("sq", "duckdb", "python")
