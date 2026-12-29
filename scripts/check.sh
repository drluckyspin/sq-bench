#!/usr/bin/env bash
# Checks that everything the benchmark needs is installed. Changes nothing. Run it with `make check`.
#   scripts/check.sh --uv-only   only check for uv, and print nothing if it's there
set -uo pipefail
cd "$(dirname "$0")/.."

GREEN=$'\033[92m'; RED=$'\033[91m'; DIM=$'\033[2m'; RESET=$'\033[0m'
failed=0
ok() { printf ' %s✔%s  %s\n' "$GREEN" "$RESET" "$1"; }
bad() { # MESSAGE FIX [DETAILS]
  printf ' %s✘%s  %s\n    %s\n' "$RED" "$RESET" "$1" "$2"
  [[ -z "${3:-}" ]] || printf '%s\n' "$3" | sed "s/^/    $DIM/; s/\$/$RESET/"
  failed=1
}

if ! command -v uv >/dev/null 2>&1; then
  bad "uv is not installed." \
    "Install it with: brew install uv, or see https://docs.astral.sh/uv/getting-started/installation/"
  exit 1
fi
[[ "${1:-}" != --uv-only ]] || exit 0
ok "$(uv --version | cut -d' ' -f1,2) is installed."

want="$(cat .python-version)"
if python="$(uv python find --no-python-downloads "$want" 2>/dev/null)"; then
  ok "Python $want is installed."
else
  python=""
  bad "Python $want is not installed." "Run: make setup"
fi

if [[ -z "$python" ]]; then
  bad "The packages and sq can't be checked without Python." "Run: make setup"
else
  if ! uv lock --check --no-python-downloads >/dev/null 2>&1; then
    bad "uv.lock is missing or doesn't match pyproject.toml." "Run: make lock"
  elif details="$(uv sync --locked --check --no-python-downloads 2>&1)"; then
    ok "Python packages match uv.lock."
  else
    # uv lists each package it would add (+) or remove (-). If there are none, show all it said.
    bad "Python packages are missing or don't match uv.lock." "Run: make setup" \
      "$(grep -E '^ [+-] ' <<<"$details" || echo "$details")"
  fi

  if details="$("$python" -m bench sq --no-download 2>&1)"; then
    ok "$details is installed."
  elif [[ "$details" == *"hasn't been downloaded"* ]]; then
    bad "$details" "Run: make setup"
  else
    bad "sq is not ready." "$details"
  fi
fi

echo
if [[ $failed -ne 0 ]]; then
  echo "Some requirements are missing."
  exit 1
fi
echo "All requirements are installed."
