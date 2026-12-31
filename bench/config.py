"""Settings, paths and constants.

Settings come from these places, highest priority first:

1. the environment, which includes `make run-full NAME=value`
2. config/quick.env, only when BENCH_PROFILE=quick (`make run-quick`)
3. .env, your own overrides, not committed
4. config/bench.env, the pinned defaults, which also defines which names are allowed
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def parse_env(path, allowed=None):
    """Read NAME=value lines. Exits on a line it can't use, so that a typo can't be ignored."""
    out = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, eq, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not eq or not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
            sys.exit("ERROR: %s:%d: expected NAME=value, got: %s" % (path, n, line))
        if allowed is not None and name not in allowed:
            sys.exit("ERROR: %s:%d: unknown setting %s. Known: %s" % (path, n, name, ", ".join(allowed)))
        quoted = re.fullmatch(r"""(['"])(.*?)\1(?:\s+#.*)?""", value)
        if quoted:
            value = quoted[2]
        else:
            value = re.split(r"(?:^|\s+)#", value, maxsplit=1)[0]
        out[name] = value
    return out


def load_settings(root=ROOT, environ=os.environ):
    """Return {name: (value, where it came from)}."""
    base = root / "config" / "bench.env"
    defaults = parse_env(base)
    settings = {k: (v, "config/bench.env") for k, v in defaults.items()}
    layers = [root / ".env"]
    if environ.get("BENCH_PROFILE"):
        layers.append(root / "config" / (environ["BENCH_PROFILE"] + ".env"))
    for path in layers:
        if path.exists():
            for k, v in parse_env(path, allowed=defaults).items():
                settings[k] = (v, str(path.relative_to(root)))
    for k in defaults:
        if k in environ:
            settings[k] = (environ[k], "environment")
    return settings


SETTINGS = load_settings()
DEFAULTS = parse_env(ROOT / "config" / "bench.env")


def setting(name):
    return SETTINGS[name][0]


def number(name, default=None):
    value = setting(name)
    if value == "" and default is not None:
        return default
    if not value.isdigit():
        sys.exit("ERROR: %s must be a whole number, got %r (from %s)" % (name, value, SETTINGS[name][1]))
    return int(value)


def choices(name, allowed):
    picked = setting(name).replace(",", " ").split()
    bad = [p for p in picked if p not in allowed]
    if bad or not picked:
        sys.exit("ERROR: %s must be one or more of: %s. Got %r (from %s)"
                 % (name, " ".join(allowed), setting(name), SETTINGS[name][1]))
    return [a for a in allowed if a in picked]


def repo_path(value):
    """A path from a setting. Relative paths are relative to the repo, whatever the current directory."""
    return ROOT / Path(value).expanduser()


DATA = repo_path(setting("BENCH_DATA") or "data")
# bench/__main__.py always sets BENCH_RESULTS. The fallback is for running one module by hand.
RESULTS = repo_path(setting("BENCH_RESULTS") or "runs/unnamed")

ALL_DATASETS = ("wiki", "datagov")
ALL_METHODS = ("sq", "duckdb", "python")

# The method. These aren't settings, because changing them makes results incomparable.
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


def data_rel(path):
    """How manifests and pairs store a file, so that the data directory can be moved."""
    return Path(path).relative_to(DATA).as_posix()
