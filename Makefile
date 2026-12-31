# -----------------------------------------------------------------------------------------------------------
# Makefile for sq-bench
# Version: 1.0.0
# -----------------------------------------------------------------------------------------------------------
# Start with `make deps`, `make check` and `make run-quick`. `make help` lists every target.
#
# Settings: config/bench.env has the pinned defaults. Override them in .env, or for one command with
# `make run-full JOBS=4`, which make passes on through the environment.
# -----------------------------------------------------------------------------------------------------------

include Common.make
include experiments/headerlab.make

# A published run to compare with, and optionally the run to compare (default: the current one)
BASE ?= results-v0.60.1
NEW ?=

.PHONY: run-quick ## Run on about 500 files per dataset. Do this before a full run.
run-quick: export BENCH_PROFILE := quick
run-quick: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Running the quick benchmark"
	@echo ""
	@$(call indented,$(BENCH) run)
	@echo ""
	@$(LOGGER) log_indent log_success "Quick benchmark finished"

.PHONY: run-full ## Run the full benchmark. Takes hours and 30 GB. Run it again to resume.
run-full: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Running the full benchmark"
	@echo ""
	@$(call indented,BENCH_PROFILE= $(BENCH) run)
	@echo ""
	@$(LOGGER) log_indent log_success "Full benchmark finished"

.PHONY: fetch ## Only download the data and build the test files
fetch: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Fetching benchmark data files"
	@echo ""
	@$(call indented,$(BENCH) fetch)
	@echo ""
	@$(LOGGER) log_indent log_success "Benchmark data is ready"

.PHONY: score ## Rebuild the report from detections already made
score: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Building the report"
	@echo ""
	@$(call indented,$(BENCH) score)
	@echo ""
	@$(LOGGER) log_indent log_success "Report built"

# Its last line is the verdict, SAME or DIFFERENT.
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
	@echo ""
	@$(LOGGER) log_indent log_success "Snapshot saved"

.PHONY: selftest ## Check the answers of sq on tiny files, and that DuckDB and csv.Sniffer run
selftest: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Testing sq, DuckDB and csv.Sniffer on tiny files"
	@echo ""
	@$(call indented,$(BENCH) selftest)
	@echo ""
	@$(LOGGER) log_indent log_success "Self-test passed"

# Not piped through `indented`, so that the table keeps its colors. It indents itself.
.PHONY: config ## Show every setting, its value and where it came from
config: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Settings"
	@echo ""
	@$(BENCH) config
