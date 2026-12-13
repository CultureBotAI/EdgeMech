# Comparing group coverage across census cutoffs

The comparison measures which source/predicate groups have an authored occurrence in each of three nested ledgers. The first ledger contains the dated operator registration. The second adds occurrences documented in subsequent public owner returns. The third adds M1-only authored reviews. Each later ledger must preserve every earlier ordinal, occurrence ID, release-row digest and review role.

Create an input JSON object with `registered`, `public_origin`, `combined`, `direct_classification`, `combined_handoff`, `release_manifest` and `eligibility` entries. Each entry gives a `file` path relative to the evidence root (or an absolute path) and its `sha256`. Supply the combined checkpoint’s SHA-256 member manifest as `combined_handoff`. It must list the combined ledger and direct-citation table with their exact paths relative to that manifest and their digests. A checkpoint can carry a byte-identical table forward by listing it under its own path.

The three ledger files use the four headerless TSV columns ordinal, occurrence ID, release-row SHA-256 and role. The direct-citation file uses eight headerless TSV columns in this order.

| Column | Meaning |
| --- | --- |
| ordinal | One-based original in the combined ledger |
| literal DOI | Citation key in the comparison |
| indexed work | Work key after alias reconciliation |
| occurrence ID | Frozen release occurrence identifier |
| row SHA-256 | Digest of the original row including its line ending |
| source role | Recorded route to the citation |
| qualification | Specific attribution recorded by the source operator |
| strict | 1 for an established generating-field link, 0 for a partial candidate |

The strict flag must agree with the source operator’s recorded qualification. For example, `matched_unique_position` and `matched_all_alternative_positions` require 1, while `some_matching_fields` and `matched_some_alternative_positions` require 0. An unfamiliar qualification requires an explicit classification before use. A literal DOI must resolve to the same indexed work across every original, including rows with flag 0. Distinct literal aliases may resolve to one work.

Run one case through the physical release and inspect its group and citation counts before running the complete comparison.

```sh
python scripts/adhoc/compare_census_origin_groups_20261213.py \
  --root "$EVIDENCE" --inputs "$INPUTS" --inputs-sha256 "$INPUTS_SHA" \
  --pilot-ordinal "$ORDINAL" --output "$OUT/pilot.json"
python scripts/adhoc/compare_census_origin_groups_20261213.py \
  --root "$EVIDENCE" --inputs "$INPUTS" --inputs-sha256 "$INPUTS_SHA" \
  --output "$OUT/full.json"
```

The reader authenticates the release and its eligibility bitmap, recovers source/predicate groups from physical rows, and validates the ledger identities against those rows. Its pilot reports the full eligible populations and counts membership for one original. Its full report validates every enrolled original. In each group, `documented` includes historical and public-report-only rows. An authored-and-historical original contributes once to both the documented and authored columns.

The citation columns project the same pinned classification onto each ledger's membership. A pair is the combination of one original and one indexed work. Several strict literal aliases for that pair count once. The overall distinct-work count deduplicates across groups. Attribution discovered after an earlier cutoff can therefore appear in that column. Establishing what the owner had registered by a particular date requires its dated source receipt.
