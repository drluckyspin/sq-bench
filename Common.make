# -----------------------------------------------------------------------------------------------------------
# Common Makefile for sq-bench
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

# Run something in .venv, which the venv target keeps up to date
RUN := uv run --no-sync
BENCH := $(RUN) python -m bench

# -----------------------------------------------------------------------------------------------------------
# Help (default target)
# -----------------------------------------------------------------------------------------------------------

.PHONY: help ## Show this help message
help:
	@$(LOGGER) log_banner
	@$(LOGGER) log_info "Available make targets:"
	@echo ""
	@$(LOGGER) grep -hE '^.PHONY: .*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk -v dim="$$(printf "$$DIM")" -v reset="$$(printf "$$RESET")" \
		'BEGIN {FS = ".PHONY: | ## "}; {printf " %-12s %s- %s%s\n", $$2, dim, $$3, reset}'
	@echo ""
	@$(LOGGER) log_info "Quick start"
	@echo " make check && make quick"

# -----------------------------------------------------------------------------------------------------------
# Check environment and tools
# -----------------------------------------------------------------------------------------------------------

.PHONY: check ## Check the tools and .env, and install Python, the packages and sq. Run this first.
check: check_tools check_env
	@$(LOGGER) log_success "Everything is installed"

# What a run needs. It leaves out check_env, which can stop to ask a question: bench/config.py checks the
# settings anyway, and a run may have no terminal to answer from.
.PHONY: check_tools
check_tools: check_header check_sq

.PHONY: check_header
check_header:
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Checking dependencies"

.PHONY: check_uv
check_uv:
	@if ! command -v uv >/dev/null 2>&1; then \
		$(LOGGER) log_error "uv is not installed. Run: brew install uv"; \
		$(LOGGER) log_indent log_dim "Without Homebrew: https://docs.astral.sh/uv/getting-started/installation/"; \
		exit 1; \
	fi; \
	UV_VERSION=$$(uv --version | cut -d' ' -f2); \
	if [ "$$(printf '%s\n%s\n' "$(UV_MIN_VERSION)" "$$UV_VERSION" | sort -V | head -n1)" != "$(UV_MIN_VERSION)" ]; then \
		$(LOGGER) log_error "uv $$UV_VERSION is too old. $(UV_MIN_VERSION) or later is needed. Run: brew upgrade uv"; \
		exit 1; \
	fi; \
	$(LOGGER) log_info_dim "uv $$UV_VERSION is installed."

# uv installs the exact Python in .python-version and the exact packages in uv.lock. Homebrew can't:
# it only has the latest of each.
.PHONY: venv
venv:
	@command -v uv >/dev/null 2>&1 || $(MAKE) --no-print-directory check_uv
	@uv sync --locked --quiet || { \
		$(LOGGER) log_error "Couldn't install Python and the packages. If you edited pyproject.toml, run: make lock"; \
		exit 1; \
	}

.PHONY: check_python
check_python: check_uv venv
	@$(LOGGER) log_info_dim "$$($(RUN) python --version) is installed (.venv)."
	@$(LOGGER) log_info_dim "Python packages match uv.lock."

.PHONY: check_sq
check_sq: check_python
	@if SQ_LINE=$$($(BENCH) sq); then \
		$(LOGGER) log_info_dim "$$(tail -n1 <<<"$$SQ_LINE") is installed."; \
	else \
		$(LOGGER) log_error "sq is not ready. The reason is above."; \
		exit 1; \
	fi

.PHONY: check_env
check_env:
	@$(CHECKENV_SCRIPT) .env

# -----------------------------------------------------------------------------------------------------------
# Development
# -----------------------------------------------------------------------------------------------------------

.PHONY: ci ## Run the linter and all the tests, as CI does
ci: lint test selftest
	@$(LOGGER) log_success "All checks passed"

.PHONY: lint ## Check the Python code
lint: venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Linting"
	@$(RUN) ruff check

.PHONY: test ## Run the unit tests. No network or sq needed.
test: venv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Running the unit tests"
	@$(RUN) python -m unittest discover -s tests

.PHONY: lock ## Update uv.lock after editing pyproject.toml
lock: check_uv
	@uv lock

.PHONY: clean ## Remove .venv and caches. Keeps downloads and results.
clean:
	@$(LOGGER) log_info "Removing .venv and caches"
	@rm -rf .venv .ruff_cache bench/__pycache__ tests/__pycache__

.PHONY: clean-all ## Also remove bin/, data/ and runs/. You'd have to download everything again.
clean-all: clean
	@$(LOGGER) log_info "Removing bin/, data/ and runs/"
	@rm -rf bin data runs
