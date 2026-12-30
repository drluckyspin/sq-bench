# -----------------------------------------------------------------------------------------------------------
# Header experiments for sq-bench
# Version: 1.0.0
# -----------------------------------------------------------------------------------------------------------
# Tries changes to sq's header rule, and small models. See experiments/README.md. The Makefile includes this.
#
# These need Go, and packages that the benchmark doesn't. The packages go in .venv-headerlab, because
# `make check` wants .venv to have exactly what the benchmark needs.
# -----------------------------------------------------------------------------------------------------------

HEADERLAB_DIR := experiments/headerlab
HEADERLAB_RUN := .venv-headerlab/bin/python -W ignore

.PHONY: headerlab ## Rerun the header experiments. Needs Go, and `make fetch` first.
headerlab: headerlab_deps
	@$(HEADERLAB_RUN) experiments/locked.py $(MAKE) --no-print-directory headerlab_steps

.PHONY: headerlab_steps
headerlab_steps: headerlab_build
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Preparing the data"
	@$(HEADERLAB_RUN) experiments/trim.py datagov wiki
	@$(HEADERLAB_RUN) experiments/gittables.py fetch
	@$(HEADERLAB_RUN) experiments/embeddings.py
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Training on Data.gov"
	@$(HEADERLAB_RUN) experiments/train.py
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Running every candidate on Wiki and GitTables"
	@$(HEADERLAB_RUN) experiments/evaluate.py run
	@$(HEADERLAB_RUN) experiments/evaluate.py check
	@$(HEADERLAB_RUN) experiments/evaluate.py report
	@$(LOGGER) log_success "Wrote experiments/results/"

.PHONY: headerlab-test ## Run the Go tests of the header experiments
headerlab-test: check_go
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Testing the header experiments"
	@cd $(HEADERLAB_DIR) && go vet ./... && go test ./...

.PHONY: headerlab_build
headerlab_build: check_go
	@mkdir -p bin
	@cd $(HEADERLAB_DIR) && go build -o ../../bin/headerlab .

.PHONY: headerlab_deps
headerlab_deps: check_uv
	@UV_PROJECT_ENVIRONMENT=.venv-headerlab uv sync --locked --quiet --group experiments

# Any Go since 1.21 downloads the version that go.mod asks for.
.PHONY: check_go
check_go:
	@command -v go >/dev/null 2>&1 || { \
		$(LOGGER) log_error "Go is not installed. Run: brew install go"; \
		$(LOGGER) log_indent log_dim "Without Homebrew: https://go.dev/doc/install"; \
		exit 1; \
	}
