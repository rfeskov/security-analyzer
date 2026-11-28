# Manual validation report

## Scope

- Pilot run: `20261125T210644-0e0ae0c176b0`.
- Review sample: all 15 repository mappings, 45 deterministic selected remediation observations, and 15 GHSA omission audits.
- Selection seed: `2026`, with project coverage, rare-class inclusion, multi-branch inclusion and balanced fill.
- Reviewer: `kimi-code`, `agent` review, not independent human validation.

Machine-readable report: `data/pilot/validation/quality-report.json`.

## Results

| Measurement | Result |
|---|---:|
| Repository mappings reviewed | 15/15 |
| Correct repository mappings | 13 |
| Incorrect repository mappings | 1 |
| Uncertain repository mappings | 1 |
| Repository precision among decided rows | 0.9286 |
| Fix mappings reviewed | 45/45 |
| Consistent fix mappings | 40 |
| Uncertain fix mappings | 5 |
| Fix-mapping precision among decided rows | 1.0 |
| Expected GHSA advisories | 101 |
| Missing GHSA advisories | 0 |
| GHSA enumeration recall | 1.0 |

Precision is conditional on decided rows and is not the overall correctness rate. Uncertain rows remain open.

## Confirmed problems

### Paramiko repository mapping

`GHSA-45x7-px36-x8w8` is a cross-ecosystem advisory. Its global `source_code_location` points to `warp-tech/russh`, while the affected PyPI package is `paramiko`, whose upstream repository is `paramiko/paramiko`.

Consequences:

- The pip vulnerability association is valid.
- `warp-tech/russh` is not a valid source for Paramiko maintenance metrics.
- Paramiko maintenance must be evaluated against `paramiko/paramiko` or excluded until corrected.

### SlixMPP repository mapping

`poezio/slixmpp` is explicitly described as a fork with homepage at Codeberg. Canonical upstream and maintained-fork authority remain uncertain; the mapping is not treated as confirmed.

## Fix mappings

The consistency review checked:

- selected fixed versions against GHSA/OSV affected ranges;
- earliest verified fixed release selection;
- deps.dev `publishedAt` against the observation timestamp;
- signed disclosure-to-release deltas;
- remediation classification.

Nebari issue #2282 remains open and is consistent with `no_fixed_release_observed`. The other five unfixed rows remain uncertain because sources do not establish either a fixed release or a reliable absence of one. They are not silently discarded and are not counted as confirmed unpatched vulnerabilities.

## Recall scope

The 1.0 recall applies only to GHSA advisory enumeration for the defined frame of 101 expected advisories. It does not establish vulnerability-to-fix mapping recall.

Fix-mapping recall remains unestimated because no exhaustive independent upstream omission audit has been performed.

## Completion status

`manual_validation` remains **in progress**:

- five fix mappings remain uncertain;
- SlixMPP requires canonical-upstream/fork-authority confirmation;
- independent human review and disagreement adjudication are still required for the research release;
- no confirmatory statistical model is fitted on this validation status.

Next steps:

1. Human review of the uncertain fix mappings and SlixMPP.
2. Independent upstream omission audit for fix mappings.
3. Adjudication and a versioned final quality report before `statistical_analysis`.
