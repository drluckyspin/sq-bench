"""Shared paths and constants. Override the data location with BENCH_DATA=/big/disk."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("BENCH_DATA", ROOT / "data"))
RESULTS = Path(os.environ.get("BENCH_RESULTS", ROOT / "results"))

SEED = 42
ROWS_REMOVED_FOR_NO_HEADER = 3   # paper: "removed the first three rows"
MIN_RECORDS = 4                  # header + 3, so the stripped copy keeps >= 1 row
DATAGOV_MAX_BYTES = 5 * 1024 * 1024
PY_SNIFFER_SAMPLE_BYTES = 32 * 1024

# Paper's Table 1 (van Renen et al., QDB'26), for side-by-side comparison.
PAPER_TABLE1 = {
    "datagov": {
        "ours":    dict(TP=7903, FP=36,    TN=7907,  FN=40),
        "duckdb":  dict(TP=7918, FP=742,   TN=7201,  FN=25),
        "python":  dict(TP=7514, FP=419,   TN=7524,  FN=429),
    },
    "wiki": {
        "ours":    dict(TP=42462, FP=108,   TN=42364, FN=10),
        "duckdb":  dict(TP=42471, FP=17201, TN=25271, FN=1),
        "python":  dict(TP=38246, FP=939,   TN=41533, FN=4226),
    },
}


def ds_dir(dataset):
    d = DATA / dataset
    d.mkdir(parents=True, exist_ok=True)
    return d
