# ecosystem-integration-tests — cross-repo contract suite
#
# Default target (`test`) runs the offline suite which skips every
# live-service marker. Live runs require the partner stacks to be up
# plus the matching env var flags.

VENV   := .venv
PYTEST := $(VENV)/bin/pytest

.DEFAULT_GOAL := help

.PHONY: help
help: ## Show available targets
	@awk 'BEGIN {FS = ":.*?## "}; /^[a-zA-Z_-]+:.*?## .*$$/{printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

.PHONY: test
test: test-offline ## Alias for test-offline

.PHONY: test-offline
test-offline: ## Run cross_repo suite without any partner-live markers
	$(PYTEST) -m cross_repo -v

.PHONY: test-live
test-live: ## Run the live-partner subset (requires env flags + running services)
	$(PYTEST) -m "requires_aome_live or requires_paom_live or requires_distiller_live or requires_fcc_installed" -v

.PHONY: test-all
test-all: ## Run every test, offline + live
	$(PYTEST) -v

.PHONY: check
check: test-offline ## Quick quality gate (offline suite only)

.PHONY: check-event-boundary
check-event-boundary: ## RT-15 S7 — run AOME's event-boundary gate + the uxlane contract tests
	cd ../aome_ext && $(MAKE) check-event-boundary
	$(PYTEST) tests/contracts/test_otel_event_boundary.py -v

.PHONY: clean
clean: ## Remove caches
	rm -rf .pytest_cache __pycache__
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
