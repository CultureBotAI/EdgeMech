# Six food-isolate morphology citations for nonblind review

These six original September release occurrences came from 7,111 eligible BacDive cell-shape occurrences with a DOI linked to the morphology field. Each selected reference points to a different species-description paper. The table gives the strain or deposits to look for when checking the paper. No scientific, calibration or production review was credited by this selection. [Field inventory, #345](https://github.com/CultureBotAI/EdgeMech/pull/345) · [Paper and field pairs, #359](https://github.com/CultureBotAI/EdgeMech/pull/359)

| Original ordinal | Raw BacDive ID / array index | Field reference | Paper and identity to check |
| ---: | --- | ---: | --- |
| 5,991,599 (canary) | 167746 / 90770 | 69515 | *Lactococcus kimchii* S-13 from kimchi, KCTC 21096 / NBRC 113348. [DOI](https://doi.org/10.1099/ijsem.0.003782) |
| 6,746,600 | 3207 / 3217 | 23192 | The cheese study describes two species. Locate the passage for *Corynebacterium casei* DPC 5298 / DSM 44701. [DOI](https://doi.org/10.1099/00207713-51-3-843) |
| 5,826,708 | 159749 / 82752 | 66674 | *Komagataeibacter cocois* WE7 from coconut milk, CGMCC 1.15338 / JCM 31140. [DOI](https://doi.org/10.1099/ijsem.0.002947) |
| 4,442,647 | 141152 / 64148 | 44073 | The banana study describes two isolates. BCRC 81020 / NBRC 112868 identify the type strain of *Lactobacillus musae*. [DOI](https://doi.org/10.1099/ijsem.0.002429) |
| 4,381,744 | 140403 / 63501 | 43493 | The brewery paper used the name *Lactobacillus cerevisiae* for a taxon now recorded as *Levilactobacillus cerevisiae*. The producer label contains 2301. DSM 100836, LMG 29073 and TUM BP 140423000-2250 tie the retained collection field to the paper. The discrepancy in strain designations remains open. [DOI](https://doi.org/10.1099/ijsem.0.002139) |
| 6,611,515 | 23 / 75 | 23238 | The cocoa study describes multiple *Acetobacter fabarum* isolates. Check which observations cover strain 985 / LMG 24244 / DSM 19596. [DOI](https://doi.org/10.1099/ijs.0.65778-0) |

The source lookup preserves all eight morphology fields, their reference IDs and DOI spans. On ordinals 6,746,600 and 4,381,744, the second field has a reference without a typed DOI (117198 and 118212 respectively). Only each first field's reference supplied the DOI shown. Twenty encoded collection identifiers accompany the six records. Taxon names and collection identifiers came from two separately authenticated projections. [Taxonomy, #390](https://github.com/CultureBotAI/EdgeMech/pull/390) · [Collection index, #383](https://github.com/CultureBotAI/EdgeMech/pull/383)

## Prior work and assignments

The six had zero matches against 488 dated eligible original assessments, 1,287 candidate IDs, both ten-case November manifests and 58 named nonblind history and administrative files, some containing complete six-axis judgments. Each file in that last inventory was reopened by its pinned content hash. The inventory covers a finite set of known files, including ignored files. Other historical work may exist.

On December 9 at 20:31–20:32 UTC a separate M5 check found zero matches against ten exact IDs in the neutral package 213 manifest (SHA-256 `ec07919dd8eab492a8f2b01f81598a8f4de6c25f67a7a639f97956e6dfba2e27`) and against named prior wave reservations, shape intake and owner records, including ignored files. The commands below reproduce the frozen local evidence. The coordinator checks active reservations immediately before assigning work.

## Reproduce the field and history checks

Use the project Python environment with SQLite deserialization available. Supply the original inventories by their content hashes pinned in the scripts. The seven historical inputs are the 475-original four-inventory result, the October taxonomy ten, the two enzyme originals, the assembly original, the historical candidate-ID ledger and the two November occurrence manifests. Supply the 58-file nonblind history roster as an array of objects with `file` relative to `SOURCE_ROOT` and `sha256`, or under the original receipt's `other_m1_checks` key. All 58 files and their digest multiset are authenticated. [Dated four-inventory result, #382](https://github.com/CultureBotAI/EdgeMech/pull/382) · [October taxonomy ten, #418](https://github.com/CultureBotAI/EdgeMech/pull/418)

```bash
set -e
umask 077
mkdir -m 700 "$OUT"

run_phase() {
  local phase="$1" dest="$OUT/$1"
  mkdir -m 700 "$dest"
  python scripts/adhoc/shortlist_food_shape_sources_20261209.py \
    --phase "$phase" --taxonomy "$TAXONOMY" --pairs "$PAIRS" --fields "$FIELDS" \
    --accessions "$ACCESSIONS" --output-directory "$dest"
  python scripts/adhoc/check_food_shape_shortlist_history_20261209.py \
    --phase "$phase" --input "$dest/field-bindings.jsonl" --output "$dest/history.json" \
    --historical-four "$HIST_FOUR" --historical-ten "$HIST_TEN" \
    --historical-two "$HIST_TWO" --historical-assembly "$HIST_ASSEMBLY" \
    --candidate-ids "$CANDIDATES" --november-round "$ROUND" --november-cohort "$COHORT" \
    --source-root "$SOURCE_ROOT" --nonblind-inventory "$NONBLIND_HISTORY_ROSTER"
  (cd "$dest" && shasum -a 256 field-bindings.jsonl deposits.tsv history.json)
}

run_phase canary
# Reopen the three files and compare the canary hashes below before running the six.
```

The reopened canary contains one occurrence and two deposits. Then run `run_phase full` in the same shell and compare its three digests.

| Output | Canary SHA-256 | Six-case SHA-256 |
| --- | --- | --- |
| Field bindings | `76c1503f2c98bb44efafbcbdf053a5627e833c57d7017f9e27ac85befa20e8c9` | `e8763f3e20fea4cfadf4849094b851594cc55f2cc8507a67a8d1c5850dd58a07` |
| Collection identifiers | `66e586cdf3ceddb0561f792fe4bdeebe936d71aa43c6a565a815d3404b25ce53` | `51bf231a607043d2ae026d7b346795c4d47988154818f0f30c029234e8d38796` |
| Bounded history check | `665ed2d4c2bd86cdec19fe347bba0ad469afc30f0ed238145f3af6dd5b65b773` | `bbafa495fc7a9b11184c693918b3a77347460c1e0c7abecfdcd50317836c944d` |
