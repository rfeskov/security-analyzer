# Container unfixed-vulnerability review

## Scope

Reviewed image:

- Tag: `opensource-security-observatory:0.1.0`;
- Image ID: `sha256:dc6ebcc6aea50d59b696ee0c45df4eb658a4f52d8a22a3e67fbbb7e8d798ee53`;
- Runtime: Python 3.12.16, Debian 13.8, non-root UID 999;
- Base: `python:3.12.16-slim-trixie` pinned by digest;
- Scanner: Trivy 0.58.2 pinned by digest.

Reports:

- `dist/container-scan-full.json` — all high/critical findings, including unfixed;
- `dist/container-scan.json` — fixable-findings gate, executed with `--ignore-unfixed` and `--exit-code 1`.

## Result

The fixable-findings gate passed:

```text
Critical findings:              0
Fixable high/critical findings: 0
```

The retained full report contains:

```text
Unfixed high findings: 53
Affected OS packages:  21
Unfixed critical:       0
```

The full report, rather than this summary, is authoritative for package and CVE details.

## Assessment

Trivy reports `FixedVersion: none` for the retained findings. The previous Python 3.12.8/Debian 12.9 image was not accepted. Moving to the current Python 3.12.16/Debian 13.8 base removed critical findings and reduced exposure; the one subsequently fixable `libzstd1` finding was patched before this review.

Current mitigations:

- non-root runtime;
- read-only Web/API service, no public jobs;
- no Git or analyzed-project build scripts in the production image;
- no collector entry point in the production image;
- data mounted read-only for the verified deployment scenario;
- Python dependency audit separately reports no known vulnerabilities in the production export.

This review does not claim the unfixed vulnerabilities are harmless and does not complete the later `security_privacy_hardening` gate.

## Reassessment conditions

Repeat both scans and update this review when:

- the base image, Python dependencies or Dockerfile changes;
- Trivy vulnerability DB is refreshed;
- a fix becomes available for any retained finding;
- deployment exposure changes, especially public jobs or write access;
- `security_privacy_hardening` or `public_read_only` is reviewed.

A newly fixable high/critical finding fails the release gate until patched or explicitly handled by a reviewed security policy.
