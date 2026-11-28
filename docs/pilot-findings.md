# Pilot findings

## Scope

Corrected pilot run: `20261125T210644-0e0ae0c176b0`.

This is an exploratory measurement-validation study, not a confirmatory test of H1/H2 and not a representative estimate for all PyPI projects.

## Sampling

- 3,313 reviewed PyPI advisory records collected from 34 GHSA pages.
- 925 unique canonical package/repository pairs satisfied the frame rules.
- Ranking: SHA-256 of seed `42`, package purl and repository URL, ascending.
- First 15 pairs selected before remediation outcomes were analyzed.
- Raw frame and ranked metadata are preserved in `data/raw/pilot-sampling` and `data/processed/pilot-sampling-frame.json`.

## Collection and coverage

```text
Projects:                         15
Canonical vulnerabilities:       118
Remediation observations:        117
Maintenance windows:             117
Fixed release timestamps:         76
Right-censored observations:      16
Projects with zero observations:   1
```

Classification:

| Class | Count |
|---|---:|
| Fix before publication | 75 |
| Fix after publication | 1 |
| No fixed release observed | 16 |
| Fixed release time unknown | 25 |

Patch availability:

```text
Available at publication: 75
Not available:            17
Unknown:                  25
```

Exclusions/source limitations:

- 37 `release_not_found` exclusions from deps.dev 404 responses;
- 1 withdrawn advisory;
- 58 validation warnings, including unvalidated repository mappings;
- all 15 mappings remain `needs_validation`.

## Project imbalance

Observations are highly concentrated by project:

- Plone: 78/117, approximately 66.7%;
- Neutron: 19/117, approximately 16.2%;
- combined: approximately 82.9%.

Vulnerability rows therefore cannot be treated as independent project observations. Project clustering and sensitivity to dominant projects are mandatory in later analysis.

## Remediation-model implication

Only one observation has a fix after publication. The current pilot is insufficient for a meaningful post-publication survival model. It does not justify fitting or interpreting Cox/AFT models.

The full study should reassess:

- sample size and number of post-publication events;
- deterministic replacement/expansion rules defined without looking at hypothesis results;
- project-level clustering and dominant-project sensitivity;
- handling of missing release timestamps as a coverage problem rather than a zero delay;
- whether patch-at-publication is a more feasible primary outcome for the defined population.

## Omission audit

Expected GHSA IDs: 101. Missing after the spelling-variant collector fix: 0, giving advisory-enumeration recall 1.0 for this defined frame. There are 17 unexpected IDs also retained for later provenance review; unexpected records are not treated as verified true positives or removed to improve the metric.

This recall covers GHSA advisory enumeration only and is not vulnerability-to-fix mapping recall.

## Verification performed

- Offline build/validate/report succeeded.
- Validation reported zero integrity errors.
- A repeated build produced identical `commits`, `fix_observations` and `project_windows` Parquet tables.
- All 117 maintenance windows were independently recomputed from the commits Parquet with zero mismatches.
- Expected non-JSON 404, cross-ecosystem advisory and GHSA package-spelling cases were added as regression tests.

Evidence:

- `data/pilot/reports/coverage-summary.json`;
- `data/pilot/reports/validation.json`;
- `data/pilot/reports/profile.json`;
- `data/pilot/reports/independent-window-check.json`;
- `data/pilot/processed/dataset-manifest.json`.

## Next step

`manual_validation` must validate repository mappings and vulnerability-to-fix associations before confirmatory statistics. In particular, source mappings derived solely from GHSA `source_code_location` must not be treated as verified package provenance.
