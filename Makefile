# -----------------------------------------------------------------------------------------------------------
# Makefile for sq-bench
# Version: 1.0.0
# -----------------------------------------------------------------------------------------------------------
# Start with `make deps`, `make check` and `make quick`. `make help` lists every target.
#
# Settings: config/bench.env has the pinned defaults. Override them in .env, or for one command with
# `make run JOBS=4`, which make passes on through the environment.
# -----------------------------------------------------------------------------------------------------------

include Common.make
include experiments/headerlab.make

# A published run to compare with, and optionally the run to compare (default: the current one)
BASE ?= results-v0.60.1
NEW ?=

.PHONY: quick ## Run on about 500 files per dataset. Do this before a full run.
quick: export BENCH_PROFILE := quick
quick: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Running the quick benchmark"
	@echo ""
	@$(call indented,$(BENCH) run)

.PHONY: run ## Run the full benchmark. Takes hours and 30 GB. Run it again to resume.
run: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Running the full benchmark"
	@echo ""
	@$(call indented,$(BENCH) run)

.PHONY: fetch ## Only download the data and build the test files
fetch: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Fetching benchmark data files"
	@echo ""
	@$(call indented,$(BENCH) fetch)

.PHONY: score ## Rebuild the report from detections already made
score: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Building the report"
	@echo ""
	@$(call indented,$(BENCH) score)

.PHONY: compare ## Check whether any answer differs from BASE (default: results-v0.60.1)
compare: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Comparing answers"
	@echo ""
	@$(call indented,$(BENCH) compare $(BASE) $(NEW))

.PHONY: snapshot ## Copy the finished run to results-<version>/, ready to commit
snapshot: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Saving a snapshot of the run"
	@echo ""
	@$(call indented,$(BENCH) snapshot)

.PHONY: selftest ## Run the real tools on tiny files with known answers
selftest: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Testing the real tools"
	@echo ""
	@$(call indented,$(BENCH) selftest)

# Not piped through `indented`, so that the table keeps its colors. It indents itself.
.PHONY: config ## Show every setting, its value and where it came from
config: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Settings"
	@echo ""
	@$(BENCH) config
