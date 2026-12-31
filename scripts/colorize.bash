#!/bin/bash

# -----------------------------------------------------------------------------------------------------------
# Script Name: colorize.bash
# Version: 1.0.0
#
# Colors a command's output with the functions in log.bash, and indents it under a make target's title.
# Common.make pipes commands through this. Lines that are already colored keep their colors. The text stays
# as it is, except for `go test -v`, which is cut down to a line per test.
#
# Usage: some_command 2>&1 | bash scripts/colorize.bash
#
# Works with bash 3.2, the version on macOS. This one belongs to sq-bench, unlike the other scripts here.
# -----------------------------------------------------------------------------------------------------------

# shellcheck source=log.bash
source "$(dirname "$0")/log.bash"

# A line from bench/progress.py and bench/__main__.py: a time, two spaces, a message
STAMPED='^([0-9]{4}-[0-9]{2}-[0-9]{2} [0-9:]{8}[+-][0-9]{4})  (.*)$'

# The log functions use `echo -e`, so a backslash in the output has to be doubled to stay one.
escape() {
  printf '%s' "${1//\\/\\\\}"
}

color_stamped() {
  local time=$1 message color
  message=$(escape "$2")
  case "$2" in
    "==> "*) color=$BLUE ;;
    FAILED*) color=$RED ;;
    Interrupted*) color=$YELLOW ;;
    Finished* | Done* | Wrote*) color=$GREEN ;;
    *) color=$WHITE ;;
  esac
  log_indent log "${DIM}${time}${RESET}  ${color}${message}"
}

# A passed test from `go test -v`, without its time. A subtest is indented under its test, by its own name.
GO_TESTS=0
GO_CASES=0
go_pass() {
  local name=${1#*--- PASS: }
  name=${name% (*}
  if [[ "$1" == " "* ]]; then
    GO_CASES=$((GO_CASES + 1))
    name=${name#*/}
    log_indent log_indent log_success "$(escape "${name//_/ }")"
  else
    GO_TESTS=$((GO_TESTS + 1))
    log_indent log_success "$(escape "$name")"
  fi
}

color_line() {
  local line=$1 text
  if [[ -z "$line" ]]; then
    echo ""
    return
  fi
  if [[ "$line" == *$'\033'* ]]; then
    printf '   %s\n' "$line"
    return
  fi
  if [[ "$line" =~ $STAMPED ]]; then
    color_stamped "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}"
    return
  fi
  text=$(escape "$line")
  case "$line" in
    # bench/selftest.py and tests/__main__.py
    "  ok   "*) log_indent log_indent log_success "${text#  ok   }" ;;
    "  FAIL "*) log_indent log_indent log_error "${text#  FAIL }" ;;
    "  skip "*) log_indent log_indent log_warning "Skipped: ${text#  skip }" ;;
    [0-9]". "* | [0-9][0-9]". "*) log_indent log_info "$text" ;;
    # go test -v: a line per test, without the lines that only repeat that
    "=== "* | PASS) ;;
    *"--- PASS: "*) go_pass "$line" ;;
    "ok  "$'\t'*)
      echo ""
      log_indent log_dim "Ran $GO_TESTS tests and $GO_CASES cases in ${line##*$'\t'}"
      ;;
    # Failures and warnings, from any tool
    ERROR* | "SELFTEST FAILED"* | FAIL* | "--- FAIL"* | DIFFERENT* | Traceback* | "error: "*)
      log_indent log_error "$text"
      ;;
    WARNING* | "warning: "* | "Files that need a label"*) log_indent log_warning "$text" ;;
    # Success. The make target itself says how it ended.
    SAME | Wrote* | Downloaded*) log_indent log_success "$text" ;;
    # Detail: uv, the number of tests and sq's version
    Resolved* | Checked* | Prepared* | Installed* | Uninstalled* | Audited* | "Ran "* | " + "* | " - "*)
      log_indent log_dim "$text"
      ;;
    "sq v"*) log_indent log_info_dim "$text" ;;
    *) log_indent log "$text" ;;
  esac
}

while IFS= read -r line || [[ -n "$line" ]]; do
  color_line "$line"
done
