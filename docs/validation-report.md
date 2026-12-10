# Manual validation report

## Scope

- Pilot run: `20261125T210644-0e0ae0c176b0`.
- Review sample: all 15 repository mappings, 45 deterministic selected remediation observations, and 15 GHSA omission audits.
- The generated upstream omission workbook covers all 117 eligible observations; all 117 have human upstream reviews, including 7 `uncertain` outcomes.
- Selection seed: `2026`, with project coverage, rare-class inclusion, multi-branch inclusion and balanced fill.
- Reviewer: `rfeskov`, human review. Reviewer independence and adjudication metadata are not complete yet.

Machine-readable report: `data/pilot/validation/quality-report.json`.

## Results

| Measurement | Result |
|---|---:|
| Repository mappings reviewed | 15/15 |
| Correct repository mappings | 14 |
| Incorrect repository mappings | 1 |
| Uncertain repository mappings | 0 |
| Repository precision among decided rows | 0.9333 |
| Fix mappings reviewed | 45/45 |
| Correct fix mappings | 39 |
| Incorrect fix mappings | 6 |
| Uncertain fix mappings | 0 |
| Fix-mapping precision among decided rows | 0.8667 |
| Upstream omission observations reviewed | 117/117 |
| Correct upstream mappings | 52 |
| Incorrect upstream mappings | 58 |
| Uncertain upstream mappings | 7 |
| True positive fixed versions | 155 |
| Unsupported collected fixed versions | 40 |
| Omitted upstream fixed versions | 67 |
| Version-level fix-mapping recall | Not estimated |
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

The implemented `RepositoryResolver` now keeps affected-package identification separate from repository resolution. On the saved GHSA/PyPI evidence it reports `registry_disagreement`, returns `resolved_repository_url=null`, and preserves `paramiko/paramiko` as a registry candidate rather than a human-verified override. An isolated live Paramiko-only run collected the advisory and 3.4.0 release while producing zero Git commits and zero maintenance windows; its project-window exclusion is `ambiguous_repository_mapping`. The original 15-project snapshot remains a legacy artifact containing russh-derived maintenance data and must not be used for Paramiko maintenance claims.

### Cross-ecosystem batch resolution

The reusable batch `scripts/check_cross_ecosystem_advisories.py` scanned all 3,313 saved GHSA advisories and found 358 multi-package advisories, including 87 cross-ecosystem advisories. It resolved 91 unique advisory/PyPI-package pairs across 42 packages. After one withdrawn advisory was excluded from assessment counts, the automatic results were 46 `match`, 16 `registry_disagreement`, and 28 `unknown`. The 16 conflict pairs span 15 advisories, including Paramiko; they are candidates for independent review, not new human labels.

Examples include:

| Advisory | PyPI package | GHSA candidate | Registry candidate |
|---|---|---|---|
| `GHSA-5844-q3fc-56rh` | `pubnub` | `pubnub/javascript` | `pubnub/python` |
| `GHSA-5v8v-66v8-mwm7` | `brotli` | `bitemyapp/brotli2-rs` | `google/brotli` |
| `GHSA-j7hp-h8jx-5ppr` | `Pillow` | `webmproject/libwebp` | `python-pillow/Pillow` |
| `GHSA-547x-748v-vp6p` | `dash-html-components` | `plotly/dash` | `plotly/dash-html-components` |
| `GHSA-mrfv-m5wm-5w6w` | `hdwallet`, `pynacl` | `paragonie/sodium_compat` | Separate package-specific repositories |

The Dash advisory also demonstrates why per-package resolution matters: `dash` is a `match`, `dash-core-components` is `unknown`, and `dash-html-components` is a conflict. A single advisory-wide repository decision would hide these differences. Full evidence is in `data/reports/cross-ecosystem-repository-resolutions.json`; an offline replay from the saved registry snapshots produced byte-identical output with SHA-256 `49d72004617162bec720a3f6ad1f8f93b65fc091bcd96432753513b4e1bc81f8`.

A dedicated human-review workbook is now generated at `data/pilot/validation/cross-ecosystem-review.csv` for all 16 conflict pairs. It includes raw GHSA/PyPI hashes, affected ranges, candidate evidence links, and `confirmed_repository_url` for the reviewer’s independent selection. Regeneration preserves review fields. `cross-ecosystem-quality.json` is scored separately from the primary `manual_validation` completion gate and currently reports 0/16 human reviews.

### SlixMPP repository mapping

`poezio/slixmpp` is explicitly described as a fork with homepage at Codeberg. Canonical upstream and maintained-fork authority remain uncertain; the mapping is not treated as confirmed.

## Fix mappings

The consistency review checked:

- selected fixed versions against GHSA/OSV affected ranges;
- earliest verified fixed release selection;
- deps.dev `publishedAt` against the observation timestamp;
- signed disclosure-to-release deltas;
- remediation classification.

Nebari issue #2282 remains open and is consistent with `no_fixed_release_observed`. Seven upstream observations remain uncertain because sources do not establish either a fixed release or a reliable absence of one. They are not silently discarded and are not counted as confirmed unpatched vulnerabilities.

## Recall scope

The 1.0 recall applies only to GHSA advisory enumeration for the defined frame of 101 expected advisories. It does not establish vulnerability-to-fix mapping recall.

Fix-mapping recall remains unestimated because no exhaustive independent upstream omission audit has been performed. The implemented `fix-omission-review.csv` and `review-metadata.json` provide the required workbook and independence/adjudication record; they do not themselves constitute human evidence. The scorer computes recall only from a complete version-level audit and keeps agent-only results below the completion gate.

## Completion status

`manual_validation` remains **in progress** under both readiness definitions:

- strict `ready_for_completion` requires all seven remaining uncertain upstream observations to be resolved and complete independence/adjudication metadata;
- `ready_with_limitations` permits documented `uncertain` outcomes, but still requires every planned row to have a human label, evidence/search scope, and complete metadata;
- the 16 cross-ecosystem rows have independent human decisions and complete evidence, so their remaining blocker is only review metadata;
- no confirmatory statistical model is fitted on this validation status.

Limited readiness permits exploratory analysis with sensitivity analysis only; it does not create a recall estimate and does not make strict completion true.

Next steps (see the [Independent Human Review Guide](human-review-guide.md) for the complete procedure):

1. Resolve the seven uncertain upstream observations or explicitly document why they must remain uncertain.
2. Complete the independent upstream omission audit for all 117 observations.
3. Complete reviewer independence/adjudication metadata and a versioned quality report before choosing the analysis mode.
