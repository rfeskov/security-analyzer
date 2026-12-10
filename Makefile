export UV_NO_EDITABLE := 1
IMAGE ?= opensource-security-observatory:0.1.0
REVIEWER_ID ?= reviewer-01

.PHONY: setup lint test test-network test-web test-tui test-remote test-graph test-saas e2e reproduce graph reproduce-graph progress progress-saas progress-saas78 web tui tui-remote saas-init saas saas-acceptance saas78-demo saas78-panels pilot-sample pilot-collect pilot-build pilot-summary check-cross-ecosystem check-cross-ecosystem-offline cross-review-prepare cross-review-score review-repository review-fix review-omissions review-cross validation-prepare validation-prepare-offline validation-review validation-score release clean-release release-manifest scan-deps container-release scan-container clean

setup:
	uv run --no-sync python -c 'import shutil,sysconfig; from pathlib import Path; shutil.rmtree(Path(sysconfig.get_path("purelib")) / "observatory", ignore_errors=True)'
	uv sync --frozen --extra dev --no-editable \
		--reinstall-package opensource-security-observatory \
		--refresh-package opensource-security-observatory

lint:
	uv run --no-sync ruff check src tests scripts
	uv run --no-sync ruff format --check src tests scripts
	uv run --no-sync mypy src/observatory scripts

test:
	uv run --no-sync pytest -m 'not network' --cov=observatory --cov-report=term-missing

test-network:
	uv run --no-sync pytest -m network

test-web:
	uv run --no-sync pytest tests/web -m 'not network'

test-tui:
	uv run --no-sync pytest tests/tui -m 'not network'

test-remote:
	uv run --no-sync pytest tests/remote tests/repositories -m 'not network'

test-graph:
	uv run --no-sync pytest tests/unit/test_dependency_graph.py tests/e2e/test_graph_cli.py -m 'not network'

test-saas:
	uv run --no-sync pytest tests/saas -m 'not network'

tui:
	uv run --no-sync obs tui --config configs/django-vertical-slice.yaml

tui-remote:
	uv run --no-sync obs tui --api http://127.0.0.1:8000

web:
	uv run --no-sync obs web --config configs/django-vertical-slice.yaml --host 127.0.0.1 --port 8000

pilot-sample:
	uv run --no-sync python scripts/build_pilot_sample.py

pilot-collect:
	uv run --no-sync obs collect --config configs/pypi-pilot-study.yaml --resume

pilot-build:
	uv run --no-sync obs build --config configs/pypi-pilot-study.yaml
	uv run --no-sync obs validate --config configs/pypi-pilot-study.yaml
	uv run --no-sync obs report --config configs/pypi-pilot-study.yaml
	uv run --no-sync python scripts/summarize_pilot.py

pilot-summary:
	uv run --no-sync python scripts/summarize_pilot.py

check-cross-ecosystem:
	uv run --no-sync python -m scripts.check_cross_ecosystem_advisories

check-cross-ecosystem-offline:
	uv run --no-sync python -m scripts.check_cross_ecosystem_advisories --registry-manifest data/raw/pilot-registry/manifest.json --registry-root data/raw/pilot-registry

cross-review-prepare:
	uv run --no-sync python -m scripts.prepare_cross_ecosystem_review

cross-review-score:
	uv run --no-sync python -m scripts.prepare_cross_ecosystem_review --score-only

review-repository:
	uv run --no-sync obs review repository --reviewer-id $(REVIEWER_ID)

review-fix:
	uv run --no-sync obs review fix-mapping --reviewer-id $(REVIEWER_ID)

review-omissions:
	uv run --no-sync obs review fix-omission --reviewer-id $(REVIEWER_ID)

review-cross:
	uv run --no-sync obs review cross-ecosystem --reviewer-id $(REVIEWER_ID)

validation-prepare:
	uv run --no-sync python scripts/prepare_manual_validation.py

validation-prepare-offline:
	uv run --no-sync python scripts/prepare_manual_validation.py --offline

validation-review:
	uv run --no-sync python scripts/review_fix_mappings.py
	uv run --no-sync python scripts/score_manual_validation.py

validation-score:
	uv run --no-sync python scripts/score_manual_validation.py

e2e:
	uv run --no-sync pytest tests/e2e -m 'not network'

progress:
	uv run --no-sync python scripts/check_progress.py roadmap.yaml

progress-saas:
	uv run --no-sync python scripts/check_progress.py roadmap-saas.yaml

progress-saas78:
	uv run --no-sync python scripts/check_progress.py roadmap-saas78.yaml

reproduce:
	uv run --no-sync obs build --config configs/django-vertical-slice.yaml
	uv run --no-sync obs validate --config configs/django-vertical-slice.yaml
	uv run --no-sync obs report --config configs/django-vertical-slice.yaml

graph:
	uv run --no-sync obs graph --package pkg:pypi/django@5.2.16 --output data/reports/django-dependency-graph.json

reproduce-graph:
	uv run --no-sync obs graph --package pkg:pypi/django@5.2.16 --run-id latest --output data/reports/django-dependency-graph.json

saas-init:
	uv run --no-sync obs saas-init

saas:
	uv run --no-sync obs saas

saas-acceptance:
	uv run --no-sync python scripts/saas_acceptance.py

saas78-demo:
	uv run --no-sync python scripts/saas_backup_recovery.py

saas78-panels:
	uv run --no-sync python scripts/saas78_panels.py --screenshots

release: clean-release
	mkdir -p dist
	uv build
	uv export --frozen --no-dev --format cyclonedx1.5 --preview-features sbom-export --output-file dist/sbom.cdx.json
	uv export --frozen --no-dev --no-editable --no-emit-project --no-hashes --format requirements-txt --output-file dist/requirements.txt
	uv run --no-sync pip-audit --requirement dist/requirements.txt --no-deps --disable-pip --strict --vulnerability-service osv --format json --output dist/dependency-scan.json
	uv run --no-sync python scripts/release_manifest.py

clean-release:
	rm -rf dist

release-manifest:
	uv run --no-sync python scripts/release_manifest.py

scan-deps:
	mkdir -p dist
	uv export --frozen --no-dev --no-editable --no-emit-project --no-hashes --format requirements-txt --output-file dist/requirements.txt
	uv run --no-sync pip-audit --requirement dist/requirements.txt --no-deps --disable-pip --strict --vulnerability-service osv --format json --output dist/dependency-scan.json

container-release:
	mkdir -p dist
	docker build --build-arg VERSION=0.1.0 --build-arg VCS_REF=$${VCS_REF:-unknown} --build-arg BUILD_DATE=$$(date -u +%Y-%m-%dT%H:%M:%SZ) -t $(IMAGE) .
	docker run --rm $(IMAGE) --help
	docker run --rm --entrypoint /opt/venv/bin/python $(IMAGE) -c 'import os; from pathlib import Path; import observatory.web as web; assert os.getuid() != 0; root = Path(web.__file__).parent; assert (root / "templates/overview.html").is_file(); assert (root / "static/app.css").is_file()'
	docker image inspect $(IMAGE) > dist/container-image-inspect.json
	uv run --no-sync python scripts/release_manifest.py

scan-container:
	command -v trivy >/dev/null 2>&1 || { echo "trivy is required for container scanning"; exit 1; }
	trivy image --format json --output dist/container-scan-full.json --severity HIGH,CRITICAL $(IMAGE)
	trivy image --ignore-unfixed --format json --output dist/container-scan.json --exit-code 1 --severity HIGH,CRITICAL $(IMAGE)
	uv run --no-sync python scripts/release_manifest.py

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov data/processed data/reports
