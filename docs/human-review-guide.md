# Independent Human Review Guide

**OpenSource Security Observatory · Pilot manual validation**  
**Purpose:** turn preliminary agent-assisted labels into defensible, independent human evidence without overstating data quality.

> **Current starting point:** 15 repository mappings, 45 selected fix mappings, and 117 exhaustive upstream observations. Existing `kimi-code` labels are preliminary and do not satisfy the completion gate.

---

## At a glance

| Review surface | Rows | Main question |
|---|---:|---|
| Repository mappings | 15 | Does this repository represent the affected package? |
| Selected fix mappings | 45 | Are fixed releases, timestamps, and classifications consistent? |
| Exhaustive upstream audit | 117 | Which fixed versions did automation miss or misclassify? |
| Collected fixed versions to check | 197 | Are they independently supported by upstream evidence? |
| Rows with no collected fixed version | 16 | Was the search exhaustive enough to support that result? |

**Workflow**

```text
Prepare → Repository review → Fix review → Upstream audit
        → Adjudication → Scoring → Human sign-off → Roadmap update
```

The most important rule is simple:

> **Do not aim for a workbook full of `correct` labels. Aim for labels that are supported by evidence. An `incorrect` result is a useful validation finding, not a failed review.**

---

## 1. What the human must certify

The scorer can check structure, completeness, reviewer types, version-set arithmetic, and metadata. It cannot determine whether:

- a repository is the canonical upstream or an appropriate maintained fork;
- a release actually fixes the vulnerability;
- a search was genuinely exhaustive;
- a reviewer is genuinely independent;
- the recorded evidence supports the written conclusion.

Those judgments remain the reviewer’s responsibility. `ready_for_completion: true` is necessary for the final gate, but it is not a substitute for human sign-off.

### Final requirements

Every reviewed row must eventually have:

- an allowed, resolved label: `correct`, `incorrect`, or `not_applicable`;
- `reviewer_type` set to `human`;
- a consistent `reviewer_id`;
- at least one direct `evidence_url`;
- useful `notes`;
- an ISO 8601 `validated_at` timestamp with a timezone.

`uncertain` is valid **during review** and can remain as a documented outcome for `ready_with_limitations`. Strict `ready_for_completion` still requires every uncertain row to be resolved or explicitly adjudicated. Limited readiness does not remove the need to review every planned row, provide evidence/search scope, and complete reviewer independence/adjudication metadata.

---

## 2. Prepare a safe review environment

1. Work from the repository root.
2. Ensure the virtual environment is installed, if it is not already available:

   ```bash
   make setup
   ```

3. Ensure all saved snapshots are physically local. On macOS, `compressed,dataless` placeholders must be materialized before offline commands; otherwise Python can block in `read()` even though it makes no HTTP requests.
4. Generate the workbooks from saved data:

   ```bash
   make validation-prepare-offline
   make validation-score
   ```

5. Inspect the baseline in [`data/pilot/validation/quality-report.json`](../data/pilot/validation/quality-report.json). Before human review, `ready_for_completion` is expected to be `false`.

### Faster option: local review workbench

You can review rows in a local Textual interface instead of editing CSV cells manually:

```bash
make review-repository REVIEWER_ID=reviewer-01
make review-fix REVIEWER_ID=reviewer-01
make review-omissions REVIEWER_ID=reviewer-01
make review-cross REVIEWER_ID=reviewer-01
```

The workbench is offline and supports all four review workbooks. The default filter shows blank, uncertain, and preliminary agent rows that still require independent human review. For each row it displays the source fields and evidence links, then lets you choose a label and fill the required review fields.

| Key/button | Action |
|---|---|
| `Ctrl+S` / **Save** | Validate and atomically save the current row with your reviewer ID and timestamp. |
| `n` / **Next pending** | Move to the next pending or uncertain row. |
| `o` / **Open evidence** | Open the best human-readable evidence URL, preferring specific upstream pages over raw API JSON. |
| `q` | Quit; press again if you have unsaved drafts. |

Raw GHSA/OSV API JSON is useful for checking `package`, `vulnerable_version_range`, `first_patched_version`, `published_at`, and `references`, but it does not by itself prove the upstream fix or canonical repository. Use the linked upstream release, tag, commit, issue, or changelog for those judgments. The workbench displays a workbook-specific checklist beside the evidence links.

The workbench does not choose labels or attest independence for you. `review-metadata.json` still needs to be completed separately. It validates required fields and the same version/repository consistency rules as the scorers, preserves drafts while you navigate, and writes only the review fields.

### Files you will use

| File | Purpose |
|---|---|
| `repository-review.csv` | Review all 15 package–repository mappings. |
| `fix-mapping-review.csv` | Review the deterministic 45-observation precision sample. |
| `omission-review.csv` | Check GHSA enumeration results; this does **not** measure fix-mapping recall. |
| `fix-omission-review.csv` | Perform the exhaustive 117-row independent upstream audit. |
| `review-metadata.json` | Record reviewer independence, adjudication procedure, and disagreements. |
| `validation-sample.json` | Confirm run ID, seed, sample sizes, and scope. |
| `quality-report.json` | Read generated quality metrics and remaining blockers. |

> **Preserve source columns.** Do not change `review_id`, observation IDs, vulnerability IDs, affected ranges, collected versions, candidate URLs, or stored timestamps to make a row look correct. Record a problem in the review fields instead.

The preparation command preserves existing review fields by `review_id`, including `upstream_fixed_versions` and `upstream_search_scope`. Nevertheless, save incremental copies or use version control for your own review work before bulk edits.

---

## 3. Use consistent review conventions

### Labels

| Label | Use when | Completion effect |
|---|---|---|
| `correct` | Evidence confirms the automated mapping or the collected/upstream version sets match. | Resolved. |
| `incorrect` | Evidence identifies a concrete mapping, version, timestamp, repository, or omission error. | Resolved; document the error for correction/exclusion. |
| `uncertain` | Evidence is insufficient or the audit is incomplete. | Blocks completion. |
| `not_applicable` | The row is outside the target task for a documented reason. | Resolved and excluded from precision/recall denominators. |

### Common fields

| Field | Convention |
|---|---|
| `reviewer_id` | Stable pseudonymous ID such as `reviewer-01`; do not use an email address. |
| `reviewer_type` | Exactly `human` for the final independent review. |
| `error_type` | Use a specific error such as `incorrect_repository_mapping`, `incorrect_fixed_version`, `incorrect_release_timestamp`, `incorrect_vulnerability_mapping`, or `incomplete_mapping`. |
| `evidence_url` | Direct evidence URL(s), separated by `;` when necessary. Never include credentials or secret query parameters. |
| `notes` | Explain what was checked, the conclusion, and any limitations. Do not merely repeat the label. |
| `validated_at` | Actual review time, for example `2026-12-07T15:30:00+03:00`. |

If you edit CSV files in a spreadsheet, keep version and timestamp columns as text. Do not allow the application to reformat versions, dates, IDs, or leading zeros.

---

## 4. Step 1 — Review the 15 repository mappings

Open [`repository-review.csv`](../data/pilot/validation/repository-review.csv) and review **every row independently**. Do not simply convert the existing agent label to `human`.

The automatic resolver adds `automatic_assessment`, `resolved_repository_url`, `mapping_status`, and `resolution_notes`. A blank `resolved_repository_url` after a conflict is intentional fail-closed behavior, not a missing registry candidate. `match` and `unknown` remain `needs_validation`; `registry_disagreement` and `ambiguous` block Git collection and legacy Git-derived maintenance tables. Registry candidates are evidence for your review, not human verification.

### For each row

1. Start with `package_purl`, `current_repository_url`, `registry_repository_urls`, and `pypi_metadata_url`.
2. Establish the package’s upstream from authoritative package/registry metadata and project-owned pages.
3. Confirm that the selected repository represents the affected package, rather than:
   - a similarly named package;
   - a downstream consumer;
   - a repository for another ecosystem;
   - a sponsorship, documentation, or unrelated organizational link;
   - an unmaintained fork presented as canonical upstream.
4. For a fork, document both canonical upstream and maintained-fork authority. A fork is not automatically wrong, but the choice must be justified for the maintenance measurement.
5. Record direct evidence and assign a label.

### Special attention

- **Paramiko:** `GHSA-45x7-px36-x8w8` is cross-ecosystem. `warp-tech/russh` is not Paramiko’s maintenance repository. The resolver reports `registry_disagreement`, leaves the resolved URL empty, and preserves `paramiko/paramiko` as a registry candidate. Independently verify that candidate and preserve the incorrect-mapping finding for correction or exclusion. The original pilot snapshot still contains legacy russh-derived maintenance data and must not be used for Paramiko maintenance claims.
- **SlixMPP:** the `poezio/slixmpp` fork and Codeberg homepage require an explicit canonical-upstream/maintained-fork decision. Do not mark it correct merely because the repository exists.
- **Other cross-ecosystem cases:** the batch report found 16 conflict pairs across 15 advisories, including Paramiko. Review the GHSA and registry candidates independently; do not copy the automatic conflict label without checking the evidence. Full report: [`cross-ecosystem-repository-resolutions.json`](../data/reports/cross-ecosystem-repository-resolutions.json).

### Cross-ecosystem review workbook

Use the dedicated 16-row workbook for these cases:

```bash
make cross-review-prepare
make cross-review-score
```

Open [`cross-ecosystem-review.csv`](../data/pilot/validation/cross-ecosystem-review.csv). It contains GHSA and registry candidates, affected packages/ranges, raw hashes, and filtered evidence leads. `resolved_repository_url` remains empty after an automatic conflict.

Fill `confirmed_repository_url` only after independently choosing the repository for the package. The label evaluates the **GHSA candidate**:

- `correct`: the GHSA candidate is valid for the package and `confirmed_repository_url` is the same repository;
- `incorrect`: the GHSA candidate is not valid. Record another valid repository in `confirmed_repository_url`, or leave it empty only when the documented decision is exclusion/no usable repository;
- `uncertain`: evidence is not yet sufficient;
- `not_applicable`: the row is outside the research target for a documented reason.

Complete the usual reviewer fields as well. `cross-ecosystem-quality.json` is separate from the primary `manual_validation` completion gate, but it uses the same `review-metadata.json` for reviewer independence and adjudication. Regeneration preserves both labels and `confirmed_repository_url`.

Use `incorrect_repository_mapping` for a wrong source repository. Do not silently replace the source URL in the workbook and then label the original automation correct.

---

## 5. Step 2 — Review the 45 selected fix mappings

Open [`fix-mapping-review.csv`](../data/pilot/validation/fix-mapping-review.csv). Review all 45 rows, including rows already marked correct by the agent.

### Verification sequence

1. **Vulnerability and package:** confirm that the advisory applies to this package and ecosystem.
2. **Affected ranges:** check every relevant GHSA/OSV range and every affected branch.
3. **Fixed versions:** verify that each collected fixed version is a genuine fix for the corresponding range. Multiple fixed branches must not be collapsed into one.
4. **Earliest verified release:** where multiple fixed releases have verified registry timestamps, confirm that the selected primary release is the earliest verified one under the protocol.
5. **Release timestamp:** use the registry’s release-publication timestamp, not a commit or tag timestamp.
6. **Signed delta:** independently calculate:

   ```text
   signed_release_delta_seconds = fixed_release_at - publication_at
   ```

7. **Classification:** confirm the result:

   | Condition | Expected classification |
   |---|---|
   | Delta `< 0` | `fix_before_publication` |
   | Delta `= 0` | `fix_at_publication` |
   | Delta `> 0` | `fix_after_publication` |
   | Fixed version known, registry timestamp unavailable | `fixed_release_time_unknown` |
   | No fixed release observed within the observation window | `no_fixed_release_observed` |

8. Fill the review fields with direct evidence and any error type.

> **Absence of evidence is not proof of no fix.** `no_fixed_release_observed` must not be presented as confirmed “unpatched.” Unfixed observations remain right-censored where required by the research protocol.

### Current uncertain rows requiring resolution

| Project | Vulnerability |
|---|---|
| `pypi-cheetah` | `CVE-2005-1632` |
| `pypi-mysql-connector-python` | `CVE-2017-3590` |
| `pypi-plone` | `CVE-2015-7315` |
| `pypi-plone` | `CVE-2016-7136` |
| `pypi-plone` | `CVE-2016-7137` |

These rows are a starting queue, not the complete human-review scope.

---

## 6. Step 3 — Perform the exhaustive upstream audit

Open [`fix-omission-review.csv`](../data/pilot/validation/fix-omission-review.csv). This is the largest and most important part of the review.

The workbook covers **all 117 eligible observations**, not only the 45-row precision sample. Its result is **version-level fix-mapping recall**.

### What each important column means

| Column | What to do |
|---|---|
| `observation_end` | Do not include releases after this cutoff in the audit set. |
| `repository_url` | Starting point only; first resolve any repository-mapping problem. |
| `collected_fixed_versions` | Versions produced by the automated pipeline. Do not edit them. |
| `candidate_upstream_urls` | Leads from saved references, not automatically accepted evidence. |
| `upstream_fixed_versions` | Enter the **complete** fixed-version set established by your independent upstream audit, separated by `;`. |
| `upstream_search_scope` | Name the sources searched and the cutoff/search boundaries. Required for every labeled row. |
| `evidence_url` | Enter the direct upstream evidence actually used for the decision. |

### Evidence hierarchy

Prefer project-owned sources:

1. upstream security advisories and release notes;
2. versioned release/tag pages and changelogs;
3. upstream issues or pull requests linked to the vulnerability;
4. upstream fix commits that identify the affected branches;
5. archived copies of project-owned material when the original is unavailable, with the archive limitation documented.

GHSA, OSV, NVD, deps.dev, PyPI advisory databases, and third-party vulnerability aggregators may help locate leads, but they are **not the independent upstream evidence** for this audit. Registry timestamps remain relevant to release timing, not to proving exhaustive upstream fix enumeration.

Never run installation, build, submodule, or project scripts from an analyzed repository.

### Per-row procedure

1. Resolve the appropriate upstream repository using the repository-review outcome.
2. Inspect the candidate leads and then independently search relevant upstream releases, tags, changelogs, security pages, issues, and commits through `observation_end`.
3. Cover every affected branch. Do not assume that two vulnerabilities in the same project share the same fixed-version set.
4. Enter the complete established set in `upstream_fixed_versions`.
5. Describe the actual search in `upstream_search_scope`, for example:

   ```text
   Upstream releases, tags, security advisories and CHANGELOG through 2026-01-01;
   branches 4.x and 5.x checked
   ```

6. Add direct evidence URLs and notes explaining the comparison.
7. Choose the label from the two version sets:

   | Comparison | Required label |
   |---|---|
   | Collected set equals upstream set | `correct` |
   | Collected set differs from upstream set | `incorrect` |
   | Search is incomplete or evidence is inconclusive | `uncertain` for now |
   | Row is outside the target task for a documented reason | `not_applicable` |

For `not_applicable`, leave the version set empty unless a meaningful set is available, and explain the exclusion in `upstream_search_scope` and `notes`.

### Empty fixed-version sets

An empty `upstream_fixed_versions` value is meaningful only when the documented search was exhaustive and found no fixed release through the cutoff.

- Collected empty + upstream empty after exhaustive search → `correct`.
- Collected empty + upstream contains a version → `incorrect` with `error_type=incomplete_mapping`.
- Search inconclusive → `uncertain`, not an empty-set claim.

### Synthetic comparison example

This example illustrates the arithmetic only; it is not pilot evidence:

```text
collected_fixed_versions = 1.0;1.1
upstream_fixed_versions  = 1.0;1.1;1.2
label                    = incorrect
error_type               = incomplete_mapping
```

The counts are:

- TP = 2 (`1.0`, `1.1` were collected and confirmed);
- FP = 0;
- FN = 1 (`1.2` was omitted);
- recall = `2 / (2 + 1)` = `0.6667`.

Use `incorrect_fixed_version` for a collected version that upstream evidence does not support. If a row contains both unsupported and omitted versions, choose the primary error type and explain both in the notes.

### Project-by-project checklist

`No collected fix` identifies rows that need particularly careful omission review; it does not mean the project is unpatched.

| Done | Project ID | Observations | No collected fix |
|---|---|---:|---:|
| [ ] | `pypi-aries-cloudagent` | 1 | 0 |
| [ ] | `pypi-cheetah` | 1 | 1 |
| [ ] | `pypi-dcnnt` | 1 | 0 |
| [ ] | `pypi-keyring` | 1 | 0 |
| [ ] | `pypi-mistune` | 2 | 0 |
| [ ] | `pypi-mysql-connector-python` | 3 | 1 |
| [ ] | `pypi-nebari` | 1 | 1 |
| [ ] | `pypi-neutron` | 19 | 1 |
| [ ] | `pypi-openstack-magnum` | 1 | 0 |
| [ ] | `pypi-paramiko` | 3 | 0 |
| [ ] | `pypi-peppol-py` | 1 | 0 |
| [ ] | `pypi-plone` | 78 | 12 |
| [ ] | `pypi-searchor` | 1 | 0 |
| [ ] | `pypi-slixmpp` | 3 | 0 |
| [ ] | `pypi-txaws` | 1 | 0 |
|  | **Total** | **117** | **16** |

You may reuse an upstream document across rows when it genuinely applies, but each row still needs its own comparison and decision.

---

## 7. Step 4 — Record independence and adjudication

Open [`review-metadata.json`](../data/pilot/validation/review-metadata.json).

Every `reviewer_id` used in the three human-reviewed CSV workbooks must appear in `independent_reviewers`. Replace preliminary agent reviewer IDs when a human takes over the row; leaving `reviewer_type=agent` anywhere in the final workbooks blocks completion.

### Minimal metadata with no unresolved disagreements

```json
{
  "schema_version": 1,
  "independent_reviewers": [
    {
      "reviewer_id": "reviewer-01",
      "independent_from_implementation": true
    }
  ],
  "adjudication_procedure": "The independent reviewer checks source disagreements against the predeclared protocol and records the resolution and direct evidence before completion.",
  "disagreements": [],
  "adjudication_complete": true
}
```

Only use `adjudication_complete: true` after the procedure has actually been completed.

### When a disagreement occurs

Add one object per disagreement to `disagreements`:

```json
{
  "review_id": "repository:example",
  "adjudicator_id": "adjudicator-01",
  "resolution": "Resolved as incorrect_repository_mapping; the selected repository is a downstream fork and is excluded from maintenance aggregation.",
  "evidence_url": "https://example.org/upstream-authority",
  "adjudicated_at": "2026-12-07T16:00:00+03:00"
}
```

The example is illustrative. Use the real review ID, adjudicator, resolution, and direct evidence. If the adjudicator also labels rows, include that person in `independent_reviewers` as well.

---

## 8. Step 5 — Score and repair the workbooks

Run:

```bash
make validation-score
```

Then open [`quality-report.json`](../data/pilot/validation/quality-report.json).

### What a complete report looks like

| Field | Required state |
|---|---|
| `repository_mapping.all_decided` | `true` |
| `repository_mapping.all_human` | `true` |
| `repository_mapping.evidence_complete` | `true` |
| `fix_mapping.all_decided` | `true` |
| `fix_mapping.all_human` | `true` |
| `fix_mapping.evidence_complete` | `true` |
| `upstream_fix_omission.counts_complete` | `true` |
| `upstream_fix_omission.all_human` | `true` |
| `upstream_fix_omission.evidence_complete` | `true` |
| `advisory_enumeration.complete` | `true` |
| `review_metadata.complete` | `true` |
| `ready_for_completion` | `true` for strict completion |
| `ready_with_limitations` | `true` for limited readiness with documented `uncertain` rows |

### Troubleshooting

| Symptom | Action |
|---|---|
| `reviewer_types` contains `agent` or `unassigned` | Complete or replace those rows with evidence-backed human review fields. |
| `all_decided=false` | Find blank and `uncertain` labels; resolve or adjudicate them. |
| `evidence_complete=false` | Fill reviewer ID, direct evidence URL, useful notes, and timestamp on every labeled row. |
| `rows_missing_search_scope` is non-empty | Document the actual upstream sources and cutoff searched on those rows. |
| `Inconsistent upstream audit labels` | `correct` requires identical sets. `incomplete_mapping` or `incorrect_fixed_version` requires different sets. Other errors, such as `incorrect_repository_mapping`, `incorrect_release_timestamp`, or `incorrect_vulnerability_mapping`, are allowed with identical sets. Fix the versions or error type, not the scorer. |
| `review_metadata.issues` mentions missing independence | Add every final human reviewer ID to `independent_reviewers`. |
| Adjudication is incomplete | Document the procedure, resolve disagreement records, then set `adjudication_complete=true`. |
| `advisory_enumeration.complete=false` | Investigate missing GHSA IDs in `omission-review.csv`; do not erase expected IDs to improve recall. |
| Saved PyPI metadata hash mismatch | Do not edit raw content or hashes manually. Restore the saved object or intentionally refresh it through the supported collection path. |
| Offline command stalls on macOS | Materialize all cloud-backed snapshot placeholders before retrying. |

To prove that regeneration preserves your work, run:

```bash
make validation-prepare-offline
make validation-score
```

Review the regenerated CSVs before accepting the final score.

---

## 9. Step 6 — Interpret and report the results honestly

The quality report separates different measurements:

- **Repository/fix-mapping precision:** quality among decided rows in the selected samples.
- **GHSA enumeration recall:** completeness of advisory ID collection for the defined frame.
- **Version-level fix-mapping recall:** completeness of fixed-version mappings across the exhaustive upstream audit.
- **Audit precision:** proportion of collected fixed versions supported by the completed upstream audit.

Do not present one measurement as proof of another. In particular:

- GHSA enumeration recall of `1.0` does not imply fix-mapping recall of `1.0`.
- Precision among decided rows is not the overall correctness rate when uncertain or unreviewed rows remain.
- An empty-set audit is not evidence of a permanent absence of fixes.
- `not_applicable` is different from zero, missing, or not collected.

Update [`docs/validation-report.md`](validation-report.md) with the actual human-reviewed counts, precision, recall, false positives, false negatives, error types, disagreements, and remaining limitations.

Incorrect rows must be corrected or explicitly excluded before affected research claims are made. If normalization or metric definitions change, use a new version, rebuild the processed dataset, and revalidate affected labels instead of mixing old and new results.

---

## 10. Step 7 — Final sign-off and roadmap update

There are now two distinct readiness outcomes.

### Strict completion

Before marking `manual_validation` as strictly complete:

- [ ] All 15 repository mappings have independent human decisions.
- [ ] All 45 selected fix mappings have independent human decisions.
- [ ] All 117 upstream observations have resolved, evidence-backed human audits.
- [ ] Paramiko and SlixMPP mapping decisions are documented.
- [ ] No blank or `uncertain` labels remain.
- [ ] Every row in the three human-reviewed workbooks has reviewer, evidence, notes, and timestamp.
- [ ] Every upstream row has a documented search scope.
- [ ] Reviewer independence and adjudication metadata are complete.
- [ ] GHSA enumeration has no missing expected IDs.
- [ ] `ready_for_completion` is `true` after a regeneration round-trip.
- [ ] `docs/validation-report.md` and `docs/current-status.md` reflect the actual results.
- [ ] A responsible human reviewer has approved the final evidence.

### Limited readiness

If the available information is insufficient for strict completion, `ready_with_limitations` can be an honest alternative. It requires:

- [ ] Every planned row has a human label, including `uncertain` where necessary.
- [ ] Every planned row has reviewer, evidence, notes, and timestamp.
- [ ] Every upstream row documents the actual search scope and cutoff.
- [ ] `uncertain` rows and missingness are described in `docs/validation-report.md`.
- [ ] Reviewer independence and adjudication metadata are complete.
- [ ] GHSA enumeration has no missing expected IDs.
- [ ] `ready_with_limitations` is `true` after a regeneration round-trip, while strict `ready_for_completion` may remain `false`.

Limited readiness permits **exploratory analysis only**, with sensitivity analysis for mapping quality and missingness. It does not justify confirmatory claims and does not create a recall value. Strict completion must remain `false` while any `uncertain` label remains.

Run the repository checks:

```bash
make lint
make test
make progress
```

Only after human sign-off should the responsible maintainer:

1. mark `manual_validation` as `done` in `roadmap.yaml`;
2. confirm its source and runtime evidence;
3. update `docs/current-status.md` and the next milestone;
4. set `next_milestone: statistical_analysis` for the continuing core track;
5. mark `statistical_analysis` as `in_progress` only when that work actually begins.

**Do not fit confirmatory statistical models while `manual_validation` is incomplete. Limited readiness is not strict completion.**

---

## Quick command reference

```bash
# Install the locked environment when needed
make setup

# Generate workbooks from local saved evidence
make validation-prepare-offline

# Score human labels and audit completeness
make validation-score

# Prepare and score the separate cross-ecosystem workbook
make cross-review-prepare
make cross-review-score

# Final repository checks
make lint
make test
make progress
```

For definitions and research constraints, see the [validation protocol](validation-protocol.md). For the current results, see the [validation report](validation-report.md).
