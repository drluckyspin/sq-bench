# -----------------------------------------------------------------------------------------------------------
# Common Makefile for sq-bench
# Version: 1.0.0
# -----------------------------------------------------------------------------------------------------------
# Logging, help, and the checks behind `make check`. The Makefile includes this and adds the benchmark.
#
# By convention:
#  - targets for users are named 'target-name', and have a .PHONY line with a "##" comment, which
#    `make help` shows
#  - targets used by other targets are named 'target_name', with no "##" comment
# -----------------------------------------------------------------------------------------------------------

# Default target
.PHONY: all
all: help

# Default shell to use
SHELL := /bin/bash

# Import so we can use the log functions
LOGGER := source scripts/log.bash &&

# Checks .env against .env.example, and creates it if it's missing
CHECKENV_SCRIPT := ./scripts/checkenv.bash

# Oldest uv known to read uv.lock
UV_MIN_VERSION := 0.8.0

# Run something in .venv, which `make deps` installs
RUN := uv run --no-sync
BENCH := $(RUN) python -m bench

# Every target prints a separator, a title and a blank line. What it does then is indented as log_indent
# does it: use log_indent for a log line, and `@$(call indented,command)` for a command's output, which
# scripts/colorize.bash colors. It ends with a log_success line that says how it went, after a blank line if
# there was any output. A unit test checks the first and last lines of every target.
# `indented` keeps the command's exit status, and ignores Ctrl-C, so that the command can still say that it
# was interrupted. The command can't contain a comma.
indented = set -o pipefail; $(1) 2>&1 | { trap '' INT; $(SHELL) scripts/colorize.bash; }
# For uv and ruff, which drop their colors when they write to a pipe
indented_color = if [ -t 1 ] && [ -z "$$NO_COLOR" ]; then export FORCE_COLOR=1; fi; $(call indented,$(1))

# So that Python's output shows up as it's written, even through a pipe
export PYTHONUNBUFFERED := 1

# -----------------------------------------------------------------------------------------------------------
# Help (default target)
# -----------------------------------------------------------------------------------------------------------

.PHONY: help ## Show this help message
help:
	@$(LOGGER) log_separator
	@$(LOGGER) log_banner
	@$(LOGGER) log_info "Available make targets:"
	@echo ""
	@$(LOGGER) grep -hE '^.PHONY: .*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk -v blue="$$(printf "$$BLUE")" -v dim="$$(printf "$$DIM")" -v reset="$$(printf "$$RESET")" \
		'BEGIN {FS = ".PHONY: | ## "}; {printf "   %s%-20s%s %s- %s%s\n", blue, $$2, reset, dim, $$3, reset}'
	@echo ""
	@$(LOGGER) log_info "Quick start"
	@echo ""
	@$(LOGGER) log_indent log "make deps && make check && make run-quick"

# -----------------------------------------------------------------------------------------------------------
# Check environment and tools
# -----------------------------------------------------------------------------------------------------------

.PHONY: check ## Check that everything needed is installed. Changes nothing.
check: check_header check_uv check_python check_packages check_sq
	@echo ""
	@$(LOGGER) log_indent log_success "Tooling check passed"

.PHONY: check-env ## Check .env against .env.example with checkenv.bash, and create or complete it
check-env:
	@$(CHECKENV_SCRIPT) --merge .env

.PHONY: check_header
check_header:
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Checking dependencies"
	@echo ""

.PHONY: check_uv
check_uv:
	@if ! command -v uv >/dev/null 2>&1; then \
		$(LOGGER) log_indent log_error "uv is not installed. Run: brew install uv"; \
		$(LOGGER) log_indent log_dim "Without Homebrew: https://docs.astral.sh/uv/getting-started/installation/"; \
		exit 1; \
	fi; \
	UV_VERSION=$$(uv --version | cut -d' ' -f2); \
	if [ "$$(printf '%s\n%s\n' "$(UV_MIN_VERSION)" "$$UV_VERSION" | sort -V | head -n1)" != "$(UV_MIN_VERSION)" ]; then \
		$(LOGGER) log_indent log_error "uv $$UV_VERSION is too old. $(UV_MIN_VERSION) or later is needed. Run: brew upgrade uv"; \
		exit 1; \
	fi; \
	$(LOGGER) log_indent log_info_dim "uv $$UV_VERSION is installed."

.PHONY: check_python
check_python: # Check whether the version of python defined in the .python-version file is installed
	@PYTHON_WANTED=$$(cat .python-version); \
	if uv python find --no-python-downloads "$$PYTHON_WANTED" >/dev/null 2>&1; then \
		$(LOGGER) log_indent log_info_dim "Python $$PYTHON_WANTED is installed."; \
	else \
		$(LOGGER) log_indent log_error "Python $$PYTHON_WANTED is not installed. Run: make deps"; \
		exit 1; \
	fi

.PHONY: check_packages
check_packages: check_venv
	@$(LOGGER) log_indent log_info_dim "Python packages match uv.lock."

.PHONY: check_sq
check_sq:
	@if SQ_LINE=$$($(BENCH) sq --no-download 2>&1); then \
		$(LOGGER) log_indent log_info_dim "$$(printf '%s\n' "$$SQ_LINE" | tail -n1) is installed."; \
	else \
		printf '%s\n' "$$SQ_LINE" | $(SHELL) scripts/colorize.bash; \
		$(LOGGER) log_indent log_error "sq is not ready. The reason is above."; \
		exit 1; \
	fi

# Prints nothing if .venv is up to date, so any target that uses it can depend on this.
.PHONY: check_venv
check_venv:
	@command -v uv >/dev/null 2>&1 || $(MAKE) --no-print-directory check_uv
	@if uv sync --locked --check --no-python-downloads >/dev/null 2>&1; then \
		exit 0; \
	fi; \
	$(LOGGER) log_indent log_error "Python packages are missing or don't match uv.lock. Run: make deps"; \
	$(LOGGER) log_indent log_dim "If you edited pyproject.toml, run this first: make lock"; \
	exit 1

# -----------------------------------------------------------------------------------------------------------
# Dependencies
# -----------------------------------------------------------------------------------------------------------

# uv installs these, not Homebrew, because the benchmark needs exact versions: the Python in
# .python-version, the packages in uv.lock and the sq release in config/bench.env.
.PHONY: deps ## Install pinned version of Python and the packages in .venv, and sq in bin/
deps: check_header check_uv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Installing Python, Python packages and sq"
	@echo ""
	@$(call indented_color,uv sync --locked)
	@$(call indented,$(BENCH) sq)
	@echo ""
	@$(LOGGER) log_indent log_success "Dependencies installed"

# -----------------------------------------------------------------------------------------------------------
# Development
# -----------------------------------------------------------------------------------------------------------

.PHONY: ci ## Install dependencies, then run the linter and all the tests, as CI does
ci: deps lint test selftest
	@echo ""
	@$(LOGGER) log_indent log_success "All checks passed"

.PHONY: lint ## Check the Python code
lint: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Linting"
	@echo ""
	@$(call indented_color,$(RUN) ruff check --quiet)
	@$(LOGGER) log_indent log_success "No problems found"

.PHONY: test ## Run the unit tests. No network or sq needed.
test: check_venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Running the unit tests"
	@echo ""
	@$(call indented,$(RUN) python -m tests)
	@echo ""
	@$(LOGGER) log_indent log_success "All unit tests passed"

.PHONY: lock ## Update uv.lock after editing pyproject.toml
lock: check_header check_uv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Updating uv.lock"
	@echo ""
	@$(call indented_color,uv lock)
	@echo ""
	@$(LOGGER) log_indent log_success "uv.lock is up to date"

.PHONY: clean ## Remove .venv and caches. Keeps downloads and results.
clean:
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Removing .venv and caches"
	@echo ""
	@rm -rf .venv .venv-headerlab .ruff_cache bench/__pycache__ experiments/__pycache__ tests/__pycache__
	@$(LOGGER) log_indent log_success "Removed"

.PHONY: clean-all ## Also remove bin/, runs/ and the downloads in data/. Keeps the files that git tracks.
clean-all: clean
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Removing bin/, runs/ and the downloads in data/"
	@echo ""
	@rm -rf bin runs
	@if [ -d data ]; then git rev-parse --git-dir >/dev/null && git ls-files -z --others data | xargs -0 rm -f && find data -type d -empty -delete; fi
	@$(LOGGER) log_indent log_success "Removed"
