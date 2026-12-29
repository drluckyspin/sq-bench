#!/usr/bin/env bash
# One command: sets up, downloads data, runs sq/DuckDB/Python header detection, writes results/REPORT.md
#
#   ./run.sh                 full run (Wiki ~42k files + Data.gov 10k attempts). Hours, mostly downloads.
#   ./run.sh --quick         ~500 files per dataset, ~15-30 min. Do this first.
#   ./run.sh --skip-datagov  Wiki only (fully reproducible half of the paper)
#
# Options: --jobs N   --datagov-n N   --skip-wiki   --skip-datagov   --quick
# Env:     SQ_BIN=/path/to/sq   (default: sq on PATH, else downloads release v$SQ_VERSION)
#          BENCH_DATA=/big/disk (default: ./data, needs ~5 GB for the full run)
#          BENCH_RESULTS=/some/dir (default: ./results)
# Progress is also appended to run.log in the results directory: tail -f results/run.log
set -euo pipefail
cd "$(dirname "$0")"

SQ_VERSION="${SQ_VERSION:-0.60.0}"
QUICK=0; SKIP_WIKI=0; SKIP_DATAGOV=0; DATAGOV_N=10000
JOBS="$( (command -v nproc >/dev/null && nproc) || sysctl -n hw.ncpu 2>/dev/null || echo 4)"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --quick) QUICK=1 ;;
    --skip-wiki) SKIP_WIKI=1 ;;
    --skip-datagov) SKIP_DATAGOV=1 ;;
    --jobs) JOBS="$2"; shift ;;
    --datagov-n) DATAGOV_N="$2"; shift ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1"; exit 2 ;;
  esac
  shift
done

LOG="${BENCH_RESULTS:-results}/run.log"
mkdir -p "$(dirname "$LOG")"
exec > >(tee -a "$LOG") 2>&1

STEPS=$((8 - SKIP_WIKI - SKIP_DATAGOV)); STEP=0; STEP_NAME=""; STEP_START=0
stamp() { date '+%Y-%m-%d %H:%M:%S%z'; }
took() { printf '%dh%02dm%02ds' $(($1 / 3600)) $(($1 % 3600 / 60)) $(($1 % 60)); }
end_step() {
  [[ -z "$STEP_NAME" ]] || echo "$(stamp)  Finished step $STEP/$STEPS in $(took $((SECONDS - STEP_START)))"
}
step() {
  end_step
  STEP=$((STEP + 1)); STEP_NAME="$*"; STEP_START=$SECONDS
  printf '\n%s  ==> Step %d/%d: %s\n' "$(stamp)" "$STEP" "$STEPS" "$STEP_NAME"
}
on_exit() {
  local rc=$?
  [[ $rc -eq 0 ]] || echo "$(stamp)  FAILED (exit $rc) in step $STEP/$STEPS: $STEP_NAME, after $(took $SECONDS)"
}
trap on_exit EXIT

# ---- Python ---------------------------------------------------------------
step "Checking Python"
PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null || { echo "python3 not found. Install Python 3.9+."; exit 1; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' \
  || { echo "Python 3.9+ required (found $("$PY" --version))."; exit 1; }
if [[ ! -x .venv/bin/python ]]; then "$PY" -m venv .venv; fi
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt
PY=.venv/bin/python

# ---- sq -------------------------------------------------------------------
step "Locating sq"
if [[ -n "${SQ_BIN:-}" ]]; then
  :
elif command -v sq >/dev/null; then
  SQ_BIN="$(command -v sq)"
else
  os="$(uname -s)"; arch="$(uname -m)"
  case "$os" in Darwin) os=macos ;; Linux) os=linux ;; *) echo "Unsupported OS $os; set SQ_BIN."; exit 1 ;; esac
  case "$arch" in x86_64|amd64) arch=amd64 ;; arm64|aarch64) arch=arm64 ;; *) echo "Unsupported arch $arch; set SQ_BIN."; exit 1 ;; esac
  url="https://github.com/neilotoole/sq/releases/download/v${SQ_VERSION}/sq-${SQ_VERSION}-${os}-${arch}.tar.gz"
  mkdir -p bin
  echo "Downloading $url"
  curl -fsSL "$url" | tar -xz -C bin sq
  SQ_BIN="$PWD/bin/sq"
fi
[[ -x "$SQ_BIN" ]] || { echo "sq not executable at $SQ_BIN"; exit 1; }
echo "Using $SQ_BIN ($("$SQ_BIN" version | head -1))"

# ---- Selftest -------------------------------------------------------------
step "Selftest"
"$PY" -m bench.selftest --sq "$SQ_BIN"

# ---- Data -----------------------------------------------------------------
DATASETS=()
if [[ $SKIP_WIKI -eq 0 ]]; then
  step "Fetching Wiki (WikiDBs-10k, ~600 MB download)"
  if [[ $QUICK -eq 1 ]]; then "$PY" -m bench.fetch_wiki --limit 500; else "$PY" -m bench.fetch_wiki; fi
  DATASETS+=(wiki)
fi
if [[ $SKIP_DATAGOV -eq 0 ]]; then
  step "Fetching Data.gov sample"
  if [[ $QUICK -eq 1 ]]; then DATAGOV_N=600; fi
  if "$PY" -m bench.fetch_datagov --n "$DATAGOV_N"; then
    DATASETS+=(datagov)
  else
    echo "WARNING: Data.gov fetch failed; continuing with the other dataset(s)."
  fi
fi
[[ ${#DATASETS[@]} -gt 0 ]] || { echo "No datasets."; exit 1; }

step "Building labelled pairs"
"$PY" -m bench.make_pairs "${DATASETS[@]}"

step "Running detectors (jobs=$JOBS)"
"$PY" -m bench.run_detect --sq "$SQ_BIN" --jobs "$JOBS" "${DATASETS[@]}"

step "Scoring"
"$PY" -m bench.score

end_step
printf '\n%s  Done in %s. Open %s/REPORT.md\n' "$(stamp)" "$(took $SECONDS)" "${BENCH_RESULTS:-results}"
