# Entry point for the benchmark. `make help` lists the targets.
#
# Settings: config/bench.env has the pinned defaults. Override them in .env, or for one command with
# `make run JOBS=4`, which make passes on through the environment.
.DEFAULT_GOAL := help
SHELL := /bin/bash

# uv creates .venv, with the Python in .python-version and the packages in uv.lock.
RUN := uv run --no-sync
BENCH := $(RUN) python -m bench

# A published run to compare with, and optionally the run to compare (default: the current one).
BASE ?= results-v0.60.0
NEW ?=

.PHONY: help
help: ## Show this help.
	@awk -F':.*## ' '/^[a-z-]+:.*## /{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

.PHONY: check
check: ## Check that everything needed is installed. Changes nothing.
	@scripts/check.sh

.PHONY: setup
setup: venv ## Install what `make check` checks for, except uv.
	@$(BENCH) sq

# Other targets depend on this, so .venv is always up to date. It's quick when there's nothing to do.
.PHONY: venv
venv:
	@scripts/check.sh --uv-only
	@uv sync --locked --quiet

.PHONY: config
config: venv ## Show every setting, its value and where it came from.
	@$(BENCH) config

# ---- Benchmark ---------------------------------------------------------------

.PHONY: quick
quick: export BENCH_PROFILE := quick
quick: venv ## Run on about 500 files per dataset. Do this before a full run.
	@$(BENCH) run

.PHONY: run
run: venv ## Run the full benchmark. Takes hours and 30 GB. Run it again to resume.
	@$(BENCH) run

.PHONY: fetch
fetch: venv ## Only download the data and build the test files.
	@$(BENCH) fetch

.PHONY: score
score: venv ## Rebuild the report from detections already made.
	@$(BENCH) score

.PHONY: compare
compare: venv ## Check whether any answer differs from BASE (default: results-v0.60.0).
	@$(BENCH) compare $(BASE) $(NEW)

.PHONY: snapshot
snapshot: venv ## Copy the finished run to results-<version>/, ready to commit.
	@$(BENCH) snapshot

# ---- Development -------------------------------------------------------------

.PHONY: ci
ci: lint test selftest ## Run the linter and all the tests, as CI does.

.PHONY: lint
lint: venv ## Check the Python code.
	@$(RUN) ruff check

.PHONY: test
test: venv ## Run the unit tests. No network or sq needed.
	@$(RUN) python -m unittest discover -s tests

.PHONY: selftest
selftest: venv ## Run the real tools on tiny files with known answers.
	@$(BENCH) selftest

.PHONY: lock
lock: ## Update uv.lock after editing pyproject.toml.
	@scripts/check.sh --uv-only
	@uv lock

.PHONY: clean
clean: ## Remove .venv and caches. Keeps downloads and results.
	rm -rf .venv .ruff_cache bench/__pycache__ tests/__pycache__

.PHONY: clean-all
clean-all: clean ## Also remove bin/, data/ and runs/. You'd have to download everything again.
	rm -rf bin data runs
