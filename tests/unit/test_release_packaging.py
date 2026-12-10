from __future__ import annotations

from pathlib import Path

import yaml


def test_production_dockerfile_is_multi_stage_and_non_root():
    root = Path(__file__).parents[2]
    dockerfile = (root / "Dockerfile").read_text()
    assert "AS build" in dockerfile
    assert "AS runtime" in dockerfile
    assert "USER observatory" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert 'ENTRYPOINT ["/opt/venv/bin/python", "-m", "observatory.cli"]' in dockerfile
    assert "apt-get install -y --no-install-recommends" in dockerfile
    for package in (
        "libc-bin",
        "libc6",
        "libssl3t64",
        "openssl",
        "openssl-provider-legacy",
        "libzstd1",
    ):
        assert package in dockerfile
    assert "apt-get install -y --no-install-recommends git" not in dockerfile


def test_release_metadata_and_license_are_declared():
    root = Path(__file__).parents[2]
    pyproject = (root / "pyproject.toml").read_text()
    assert 'license = "Apache-2.0"' in pyproject
    assert 'license-files = ["LICENSE"]' in pyproject
    assert (root / "LICENSE").read_text().lstrip().startswith("Apache License")
    assert (root / "CHANGELOG.md").exists()


def test_release_automation_is_declared():
    root = Path(__file__).parents[2]
    makefile = (root / "Makefile").read_text()
    assert "--format cyclonedx1.5" in makefile
    assert "pip-audit" in makefile
    assert "release_manifest.py" in makefile
    ci = yaml.safe_load((root / ".github/workflows/ci.yml").read_text())
    assert ci["jobs"]["checks"]["steps"]
    ci_text = (root / ".github/workflows/ci.yml").read_text()
    assert "make release" in ci_text
    assert "aquasec/trivy:0.58.2" in ci_text
    assert "--ignore-unfixed" in ci_text
    assert "container-scan-full.json" in ci_text
    assert "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02" in ci_text
