# API ZYM valine well in the BacDive producer

The September graph contains two distinct assertions. Original 2,907,487 assigns the API ZYM valine arylamidase test to aminopeptidase B, EC:3.4.11.6, with assay-metadata as its source. Original 4,842,406 assigns a negative result for that enzyme to *Lactococcus lactis* DSM 20481, with BacDive as its source. BacDive record 14702 actually records a negative result for the **well**. Its parent reference 120528 points to the CIP catalogue. It has no field-linked DOI. The record's 42 DOI mentions have other owners. The protected kit table supplied the exact enzyme assignment. [Source correction](https://github.com/CultureBotAI/assay-metadata/pull/23)

The September source contained 10,768 distinct strain subjects with same-sign links to this well and this EC, including 3,048 positive and 7,720 negative. That count describes the original graph. The native producer comparison below used **one original strain result** and the complete registered kit file. The four runs use the same selected raw record, sign, parent reference and pinned GO and METPO inputs. The fixture replaces unrelated setup and calls the producer’s ordinary assay initialization and run logic for these inputs. It generates fresh output TSVs. It does not rebuild a released graph.

| Change | Complete-kit native comparison on the one result |
| --- | --- |
| Historical producer, corrected kit | 659 node and 1,064 edge rows identical across arms. One EC node removed. Five edges removed. Two assigned the EC and GO targets to the well, two propagated those assignments to the strain, and one represented the genuine signed well observation. The shared GO node remains in the full kit. |
| Maintained producer, same corrected kit, observation fix | All 659 node rows and all 1,064 earlier edge rows preserved. One signed strain-to-well edge added, with the BacDive record URL. No exact EC, GO or KO edge from this well or strain is added. |

Rows compare every output column and preserve multiplicity. Physical edge order can change. The September producer used RO:0002215 in the signed observation’s relation column. The maintained producer uses the same METPO term in predicate and relation. The source sign is supported. Strict modeling remains open because METPO:2000302 and METPO:2000303 have enzyme range, while the assay node denotes a Procedure. The draft preserves an established query pattern pending an explicit release decision. A later graph containing these changes requires separate verification. These replays add zero scientific, calibration, and production reviews. [KG-Microbe producer PR](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2158) · [Strict model finding](https://github.com/CultureBotAI/EdgeMech/issues/564)

## Reproduce the bounded comparison

Use KG checkouts at the historical producer `1408e7099d039026d7611c240938d8e177753406`, maintained parent `eea874265c1a08d02aa84ed55f61350b30eb4407` and repaired producer `61576d270cc100997dd9c8950f3aea3fdfd38f39`. Supply the historical data root with its raw manifests, original BacDive download, GO database and METPO template. Use the served baseline and corrected JSON from assay-metadata revisions `441eeb4d8c16f70300cbb382980852fb79306464` and `e23ada9874cc11ed6d015f261b91c6d32f5ec14a`. The replay hashes the entire original download while extracting the single field. Use the KG Python environment with its test dependencies and a fresh private output directory. [Native replay](../../scripts/adhoc/replay_valine_well_20261210.py) · [Complete occurrence-preserving comparison](../../scripts/adhoc/compare_valine_assay_replays_20261210.py)

```bash
set -eu
umask 077
mkdir -m 700 "$OUT"
run_arm() {
  "$KG_PYTHON" -I -B scripts/adhoc/replay_valine_well_20261210.py \
    --phase "$1" --out "$OUT/$1-$2" --kg-code "$3" --kg-revision "$4" \
    --kg-data "$KG_DATA" --arm "$5" --kit "$6"
}
phase() {
  run_arm "$1" base "$HISTORICAL" 1408e7099d039026d7611c240938d8e177753406 baseline "$OLD_KIT"
  run_arm "$1" source "$HISTORICAL" 1408e7099d039026d7611c240938d8e177753406 candidate "$NEW_KIT"
  run_arm "$1" parent "$MAINTAINED" eea874265c1a08d02aa84ed55f61350b30eb4407 candidate "$NEW_KIT"
  run_arm "$1" repaired "$REPAIRED" 61576d270cc100997dd9c8950f3aea3fdfd38f39 candidate "$NEW_KIT"
  "$KG_PYTHON" -I -B scripts/adhoc/compare_valine_assay_replays_20261210.py \
    --phase "$1" --baseline "$OUT/$1-base" --candidate "$OUT/$1-source" \
    --parent "$OUT/$1-parent" --repaired "$OUT/$1-repaired" --output "$OUT/$1.json"
}
phase one-well
printf '%s  %s\n' 2dff4397afbf8266c4b2a6e8a2797554b3a22f44a78767000d3135fe4fc90edf "$OUT/one-well.json" | shasum -a 256 -c -
phase all-kits
printf '%s  %s\n' 3d5f89ac789090f45abbead6f5ba883514525935d4c0407b721757cfa222242f "$OUT/all-kits.json" | shasum -a 256 -c -
```
