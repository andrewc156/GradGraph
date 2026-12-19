WEB = npm --prefix apps/web
.PHONY: install types build demo test e2e pages test-pages
install:
	uv sync --frozen
	$(WEB) ci --no-audit --no-fund
	cd apps/web && npx playwright install $(PLAYWRIGHT_FLAGS) chromium

types:
	uv run python -m scripts.schema
	$(WEB) run types

build:
	$(WEB) run build

pages:
	npm --prefix apps/pages ci --ignore-scripts --no-audit --no-fund
	uv run --frozen python -m scripts.build_pages

test-pages: pages
	$(WEB) run e2e -- --config=playwright.pages.config.ts

demo: build
	uv run uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --no-access-log

test:
	uv run pytest -q
	$(WEB) test
	$(MAKE) e2e

e2e: build
	$(WEB) run e2e

.PHONY: lint verify
lint:
	uv run ruff check
	uv run ruff format --check
	cd apps/web && npx prettier --check 'src/**/*.{ts,tsx,css}' '!src/api.generated.ts' 'e2e/*.ts' 'pages-tests/*.ts' playwright.pages.config.ts ../pages/worker.js

verify:
	uv lock --check
	$(MAKE) lint
	$(MAKE) catalogs
	$(MAKE) rebuild
	$(MAKE) types
	$(MAKE) test

.PHONY: catalogs rebuild
catalogs:
	uv run python -m scripts.catalogs --check
	uv run python -m scripts.course_directory
	uv run python -m scripts.ecore_evidence
	uv run python -m scripts.coverage_report --check
	uv run python -m scripts.forecast --check
	uv run python -m scripts.registration_report --check

rebuild:
	uv run python -m scripts.catalogs
	uv run python -m scripts.course_directory --write-zero
	uv run python -m scripts.coverage_report
	uv run python -m scripts.forecast
	uv run python -m scripts.registration_report

.PHONY: replay
replay:
	@test -n "$(CAPTURES)" || { echo "Supply CAPTURES=/path/to/reviewed-captures. See docs/import.md."; exit 2; }
	uv run --frozen python -m scripts.replay_catalogs "$(CAPTURES)"
	uv run --frozen python -m scripts.registration_evidence "$(CAPTURES)/soar-2026.pdf"
	uv run --frozen python -m scripts.owl_evidence "$(CAPTURES)"
	uv run --frozen python -m scripts.placement_evidence "$(CAPTURES)"
	uv run --frozen python -m scripts.ecore_evidence --table "$(CAPTURES)/usg-ksu.txt" --pdf "$(CAPTURES)/soar-2026.pdf"
	uv run --frozen python -m scripts.forecast --replay "$(CAPTURES)"

.PHONY: stress stress-audits
stress-audits:
	GRADGRAPH_ALL_CREDITS=1 uv run pytest -q tests/test_audit_integrity.py

stress:
	@uv run python -m scripts.stress_plans

.PHONY: benchmark benchmark-browser
benchmark:
	@uv run python -m scripts.benchmark

benchmark-browser: build
	mkdir -p .cache
	GRADGRAPH_TIMINGS="$(CURDIR)/.cache/benchmark-browser.json" $(WEB) run e2e -- timings.spec.ts
	cat .cache/benchmark-browser.json
