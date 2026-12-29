# -----------------------------------------------------------------------------------------------------------
# Makefile for sq-bench
# -----------------------------------------------------------------------------------------------------------
# Start with `make check`, then `make quick`. `make help` lists every target.
#
# Settings: config/bench.env has the pinned defaults. Override them in .env, or for one command with
# `make run JOBS=4`, which make passes on through the environment.
# -----------------------------------------------------------------------------------------------------------

include Common.make

# A published run to compare with, and optionally the run to compare (default: the current one)
BASE ?= results-v0.60.0
NEW ?=

.PHONY: quick ## Run on about 500 files per dataset. Do this before a full run.
quick: export BENCH_PROFILE := quick
quick: check_tools
	@$(BENCH) run

.PHONY: run ## Run the full benchmark. Takes hours and 30 GB. Run it again to resume.
run: check_tools
	@$(BENCH) run

.PHONY: fetch ## Only download the data and build the test files
fetch: check_tools
	@$(BENCH) fetch

.PHONY: score ## Rebuild the report from detections already made
score: venv
	@$(BENCH) score

.PHONY: compare ## Check whether any answer differs from BASE (default: results-v0.60.0)
compare: venv
	@$(BENCH) compare $(BASE) $(NEW)

.PHONY: snapshot ## Copy the finished run to results-<version>/, ready to commit
snapshot: venv
	@$(BENCH) snapshot

.PHONY: selftest ## Run the real tools on tiny files with known answers
selftest: venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Testing the real tools"
	@$(BENCH) selftest

.PHONY: config ## Show every setting, its value and where it came from
config: venv
	@$(BENCH) config
