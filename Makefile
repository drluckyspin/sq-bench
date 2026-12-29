# Entry point for the benchmark. `make help` lists the targets.
#
# Settings: config/bench.env has the pinned defaults. Override them in .env, or for one command with
# `make run JOBS=4`, which make passes on through the environment.
.DEFAULT_GOAL := help
SHELL := /bin/bash

# Only used to create .venv. The published results used Python 3.12, and csv.Sniffer is part of Python.
PYTHON ?= $(shell command -v python3.12 || echo python3)
PY := .venv/bin/python
BENCH := $(PY) -m bench

# A published run to compare with, and optionally the run to compare (default: the current one).
BASE ?= results-v0.60.0
NEW ?=

.PHONY: help
help: ## Show this help.
	@awk -F':.*## ' '/^[a-z-]+:.*## /{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

.venv/.installed: requirements.txt requirements-dev.txt
	@$(PYTHON) -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
		|| { echo "Python 3.11+ is required, but $(PYTHON) is $$($(PYTHON) --version). Set PYTHON."; exit 1; }
	@test -x $(PY) || $(PYTHON) -m venv .venv
	@$(PY) -m pip install -q --disable-pip-version-check --require-hashes -r requirements-dev.txt
	@touch $@

.PHONY: setup
setup: .venv/.installed ## Create .venv with the pinned dependencies. Other targets do this for you.

.PHONY: config
config: setup ## Show every setting, its value and where it came from.
	@$(BENCH) config

# ---- Benchmark ---------------------------------------------------------------

.PHONY: quick
quick: export BENCH_PROFILE := quick
quick: setup ## Run on about 500 files per dataset. Do this first.
	@$(BENCH) run

.PHONY: run
run: setup ## Run the full benchmark. Takes hours and 30 GB. Run it again to resume.
	@$(BENCH) run

.PHONY: fetch
fetch: setup ## Only download the data and build the test files.
	@$(BENCH) fetch

.PHONY: score
score: setup ## Rebuild the report from detections already made.
	@$(BENCH) score

.PHONY: compare
compare: setup ## Check whether any answer differs from BASE (default: results-v0.60.0).
	@$(BENCH) compare $(BASE) $(NEW)

.PHONY: snapshot
snapshot: setup ## Copy the finished run to results-<version>/, ready to commit.
	@$(BENCH) snapshot

# ---- Development -------------------------------------------------------------

.PHONY: check
check: lint test selftest ## Run everything CI runs.

.PHONY: lint
lint: setup ## Check the Python code.
	@.venv/bin/ruff check

.PHONY: test
test: setup ## Run the unit tests. No network or sq needed.
	@$(PY) -m unittest discover -s tests

.PHONY: selftest
selftest: setup ## Run the real tools on tiny files with known answers.
	@$(BENCH) selftest

.PHONY: lock
lock: setup ## Update requirements*.txt after editing requirements*.in.
	@CUSTOM_COMPILE_COMMAND="make lock" .venv/bin/pip-compile -q --generate-hashes --strip-extras -o requirements.txt requirements.in
	@CUSTOM_COMPILE_COMMAND="make lock" .venv/bin/pip-compile -q --generate-hashes --strip-extras --allow-unsafe -o requirements-dev.txt requirements-dev.in

.PHONY: clean
clean: ## Remove .venv and caches. Keeps downloads and results.
	rm -rf .venv .ruff_cache bench/__pycache__ tests/__pycache__

.PHONY: clean-all
clean-all: clean ## Also remove bin/, data/ and runs/. You'd have to download everything again.
	rm -rf bin data runs
