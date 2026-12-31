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

.PHONY: run-header-training ## Try to improve sq's header rule with small models. About 10 minutes, after `make fetch`.
run-header-training: headerlab_deps
	@$(HEADERLAB_RUN) experiments/locked.py $(MAKE) --no-print-directory headerlab_steps

.PHONY: headerlab_steps
headerlab_steps: headerlab_build
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Preparing the data"
	@echo ""
	@$(call indented,$(HEADERLAB_RUN) experiments/trim.py datagov wiki)
	@$(call indented,$(HEADERLAB_RUN) experiments/gittables.py fetch)
	@$(call indented,$(HEADERLAB_RUN) experiments/embeddings.py)
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Training on Data.gov"
	@echo ""
	@$(call indented,$(HEADERLAB_RUN) experiments/train.py)
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Running every candidate on Wiki and GitTables"
	@echo ""
	@$(call indented,$(HEADERLAB_RUN) experiments/evaluate.py run)
	@$(call indented,$(HEADERLAB_RUN) experiments/evaluate.py check)
	@$(call indented,$(HEADERLAB_RUN) experiments/evaluate.py report); status=$$?; \
	if [ $$status -eq 0 ]; then \
		echo ""; $(LOGGER) log_indent log_success "Wrote experiments/results/"; \
	elif [ $$status -eq 3 ]; then \
		echo ""; $(LOGGER) log_indent log_warning "Stopped before writing the results. See above."; \
	else \
		exit $$status; \
	fi

# -v gives a line per test, and -count=1 runs the tests again instead of reusing a cached result.
.PHONY: test-header-training ## Run the Go unit tests of the header training code. Needs Go.
test-header-training: check_go
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Running the Go unit tests of the header training code"
	@echo ""
	@$(call indented,{ cd $(HEADERLAB_DIR) && go vet ./...; })
	@$(LOGGER) log_indent log_success "go vet found no problems"
	@$(call indented,{ cd $(HEADERLAB_DIR) && go test -v -count=1 ./...; })
	@echo ""
	@$(LOGGER) log_indent log_success "All Go tests passed"

.PHONY: headerlab_build
headerlab_build: check_go
	@mkdir -p bin
	@$(call indented,{ cd $(HEADERLAB_DIR) && go build -o ../../bin/headerlab .; })

.PHONY: headerlab_deps
headerlab_deps: check_header check_uv
	@$(LOGGER) log_separator
	@$(LOGGER) log_info "Installing the experiments' packages"
	@echo ""
	@$(call indented_color,UV_PROJECT_ENVIRONMENT=.venv-headerlab uv sync --locked --group experiments)
	@echo ""
	@$(LOGGER) log_indent log_success "Packages installed"

# Any Go since 1.21 downloads the version that go.mod asks for.
.PHONY: check_go
check_go:
	@command -v go >/dev/null 2>&1 || { \
		$(LOGGER) log_indent log_error "Go is not installed. Run: brew install go"; \
		$(LOGGER) log_indent log_dim "Without Homebrew: https://go.dev/doc/install"; \
		exit 1; \
	}
