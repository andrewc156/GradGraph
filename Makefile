WEB = npm --prefix apps/web
.PHONY: install types build demo test e2e
install:
	uv sync --frozen
	$(WEB) ci
	cd apps/web && npx playwright install chromium

types:
	uv run python -m scripts.schema
	$(WEB) run types

build:
	$(WEB) run build

demo: build
	uv run uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --no-access-log

test:
	uv run pytest -q
	$(WEB) test
	$(MAKE) e2e

e2e: build
	$(WEB) run e2e

.PHONY: catalogs rebuild
catalogs:
	uv run python -m scripts.catalogs --check
	uv run python -m scripts.coverage_report --check
	uv run python -m scripts.forecast --check
	uv run python -m scripts.registration_report --check

rebuild:
	uv run python -m scripts.catalogs
	uv run python -m scripts.coverage_report
	uv run python -m scripts.forecast
	uv run python -m scripts.registration_report

.PHONY: benchmark benchmark-browser
benchmark:
	@uv run python -m scripts.benchmark

benchmark-browser: build
	mkdir -p .cache
	GRADGRAPH_TIMINGS="$(CURDIR)/.cache/benchmark-browser.json" $(WEB) run e2e -- timings.spec.ts
	cat .cache/benchmark-browser.json
