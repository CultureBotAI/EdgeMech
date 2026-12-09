---
name: edgemech-review-coverage
description: Audit historical EdgeMech review coverage across Git, ignored ledgers, transform Parquet and M5 calibration records. Use when asked how many edges were reviewed, by which method, or how many qualify for production.
---

# Audit EdgeMech review coverage

Report the population, unit, method and evidence date beside every count. Lead with individually assessed occurrences, bulk-screened rows and admitted production coverage. A single total can hide three different answers.

## Locate the evidence

Identify the EdgeMech checkout and revision. Use `git log --all -- <path>` for history and `git show <ref>:<path>` for campaign records outside the current branch. Search named repository and agent-work roots with `rg --files -uu` (including ignored and hidden files), then narrow to relevant manifests. Include M5 campaign checkouts and local retained archives when available. Record which sources you could inspect. Missing private files in a checkout leave those counts unverified there.

| Source in the EdgeMech checkout | Question it answers |
| --- | --- |
| `workspace/full-snapshot-review-ledger-20261109/full-snapshot-*-review-ledger-manifest.json`, individual index and cohort table | Merged-export population, individual withholding decisions and rows covered only by a cohort decision. Check source/census digests, decision IDs and quote fields. |
| `workspace/full-snapshot-review-ledger-20261109/m5-non-ontology-review-final-summary.json` and its referenced Parquet | Per-transform rule labels for node presence, content and snippet source. Check row groups or `parquet_file_metadata` on M5. Inspect the worker's labeling rule before interpreting a label such as `accurate_direct_evidence`. |
| `workspace/review-coverage-*.json` and `docs/validation/{scientific-followups,chemical-scope-metadata}-20261110.md` | Individual historical decisions, overlap with the quote pilot, final outcomes, quote representations and admissions. Select the documented revision by digest. Earlier runs can score the same IDs differently. |
| `artifacts/edge-{sample-review-20261112,recanary-20261113}/` | Join each cohort's `canary.jsonl`, `source-adjudications.json` and `scientific-ledger.jsonl` by occurrence ID. Tabulate fidelity and science separately. The parent `manifest.jsonl` is a sampling frame. |
| `artifacts/edge-calibration-20261115/cohort.json`, `reviews/structured/`, M5 private reviewer roots | Compare exact selected cases with the retained sample. Count original reviewer A/B reports, adjudications, canonical saves, independent readbacks and unique occurrences separately. |
| Campaign ref `docs/validation/restart-membership-timing-observations-20261127.md` and M5 restart accounting | Candidate references matched or unobserved in a particular export. Retain projection/source-version IDs and fixtures with their dispositions. Membership and queue accounting do not confer review credit. |

The maintained `src/edgemech/review_coverage.py` and `scripts/adhoc/audit_prior_review_coverage_20261109.py` describe how to verify the legacy index, decision waves and pinned pilot. Prefer existing verified artifacts for a status request. When checking a Parquet footer, DuckDB can open `:memory:` and read the named file without writing to its source.

## Reconcile identities

Count an occurrence under its source manifest, member, original row and hash. When “edge” could also mean a distinct assertion, check original subject–predicate–object tuples separately. For the quote pilot join assessed IDs to `workspace/literature-cohort-full-v2-20261109/occurrences.json` and take `.fields`; for the retained sample take the three fields in each `canary.jsonl`. Verify that each selected ID maps exactly once before deduplicating tuples. A projected copy, repeated reviewer turn, YAML/Markdown pair or helper report can refer to the same occurrence. Across different releases or unbridged source populations, label an exact ID union as **ID strings**.

For the retained November ledgers, run the following from the checkout root. Confirm the coverage artifact against the digest published in `docs/validation/chemical-scope-metadata-20261110.md`. If the checkout lacks this ignored file, set `EDGEMECH_COVERAGE_JSON` to a verified copy. The December two-Mac audit kept one at `~/agent-work/EdgeMech/historical-review-audit-20261208/evidence/review-coverage-chemical-scope-v3-20261110.json` on M5. For later campaigns update the inputs to match their recorded pins.

```sh
jq -n \
  --slurpfile coverage "${EDGEMECH_COVERAGE_JSON:-workspace/review-coverage-chemical-scope-v3-20261110.json}" \
  --slurpfile first artifacts/edge-sample-review-20261112/scientific-ledger.jsonl \
  --slurpfile fresh artifacts/edge-recanary-20261113/scientific-ledger.jsonl \
  --slurpfile a_rows artifacts/edge-sample-review-20261112/canary.jsonl \
  --slurpfile b_rows artifacts/edge-recanary-20261113/canary.jsonl \
  --slurpfile a_src artifacts/edge-sample-review-20261112/source-adjudications.json \
  --slurpfile b_src artifacts/edge-recanary-20261113/source-adjudications.json \
  --slurpfile calibration artifacts/edge-calibration-20261115/cohort.json '
  def checked:
    if type != "array" then error("expected ID array")
    elif any(.[]; if type=="string" then (test("^urn:kg-microbe:occurrence:v1:[0-9a-f]{64}$")|not) else true end)
      then error("unexpected occurrence ID, inspect schema and identity version")
    elif length != (unique|length) then error("duplicate occurrence ID")
    else sort end;
  def ids: map(.occurrence_id) | checked;
  def verdicts: group_by(.verdict) | map({key:.[0].verdict, value:length}) | from_entries;
  def common($a; $b): $a - ($a - $b);
  ($coverage[0].individual_decision_or_assessment_ids | checked | unique) as $prior |
  ($coverage[0].current_assessed_occurrence_ids | checked | unique) as $pilot |
  ($first | ids) as $a | ($fresh | ids) as $b |
  if ($a_rows|ids)!=$a or ($a_src[0]|ids)!=$a or ($b_rows|ids)!=$b or ($b_src[0]|ids)!=$b
    then error("source, science and canary IDs differ") else . end |
  (($a + $b) | unique) as $sample |
  ($calibration[0].cases | ids) as $cal |
  {prior_decision_or_assessment_ids: ($prior|length),
   quote_pilot_ids: ($pilot|length),
   first: {rows: ($first|length), ids: ($a|length)},
   fresh: {rows: ($fresh|length), ids: ($b|length)},
   first_fresh_overlap: (common($a;$b)|length),
   sample_unique: ($sample|length), prior_sample_overlap: (common($prior;$sample)|length),
   historical_union_of_id_strings: (($prior + $sample)|unique|length),
   scientific_assessment_id_strings: (($pilot + $sample)|unique|length),
   calibration_ids: ($cal|length), calibration_outside_sample: ($cal - $sample),
   first_science: ($first|verdicts), fresh_science: ($fresh|verdicts),
   sample_scientific_verdicts: (($first+$fresh)|verdicts),
   sample_source_fidelity: (($a_src[0]+$b_src[0])|verdicts)}'
```

Investigate duplicate IDs, changed input pins or missing cohort members before totaling. Retain the original categories when comparing rounds. The fresh 50 used an explicit applicability rule, whereas some nonbiological cases in the first 50 were marked `NOT_ASSESSABLE`. A faithful source record can still have no independent literature support. For paper evidence, distinguish database citations, abstracts, inspected full text and verified claim-matched quotations. Include organism/strain and direction limitations where material.

## Reconcile current depth

On M5, start at `~/agent-work/EdgeMech/restart-20261120`. Check the dated coordinator receipts under `coordinator-publication-*`, then inspect any newer case-specific save/readback files in their named checkout. For a claimed save, verify the canonical YAML/Markdown pair and its review/occurrence binding. For independent acceptance, locate the saved comparison or final handoff and state which step completed. Check explicit scientific calibration, production credit and expansion flags. Use the six axes from the applicable profile: claim, literature, relation, subject node, object node and source fidelity. High agreement can consist of unresolved labels across every case.

Conclude with a table of review depths, the two axis distributions where available, and the strongest evidence-backed coverage count for each population. Cite the source artifact or receipt. Keep candidate fixes, engineering validation, curator decisions and verified corrections in a released graph distinct.

