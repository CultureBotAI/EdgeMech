# Direct BacDive cell morphology references on 167 authored originals

Seventy-three originals fell in the two frozen BacDive observation inventories. Seventy have a literal DOI on the reference named by a matching observation. Each of those 70 has one such DOI, with **29 distinct literal keys** across them. The comparison verified the physical September occurrence identity and eligibility for all 167 originals. The other 94 fall outside these two inventories. No enrolled BacDive variable-Gram original was omitted by restricting the Gram inventory to its two signs. [Direct BacDive record inventory](https://github.com/CultureBotAI/EdgeMech/pull/711)

| Citation on the matching observation | Cell shape | Signed Gram stain | Total originals |
| --- | ---: | ---: | ---: |
| Compilation DOI only | 10 | 6 | 16 |
| Another DOI | 26 | 28 | 54 |
| Resolved catalogue reference without a DOI | 0 | 3 | 3 |
| **Total** | **36** | **37** | **73** |

The 73 originals have 82 matching raw observations. Seventy observations have a directly linked DOI and twelve have DOI-free references. Nine originals contribute one observation of each kind. The three originals with only a DOI-free field reference link to a collection catalogue URL and have no PMID on that reference. Each also has reference, bibliography and BacDive record-version DOIs elsewhere in its record. The lookup preserves those roles and the raw pointer for each. Across the 73 records' occurrence contexts, the role-specific sets contain 77 reference keys, 105 bibliography keys and 57 versioned BacDive record keys. The sets can overlap. [Cell-shape field inventory](https://github.com/CultureBotAI/EdgeMech/pull/345) · [Signed Gram-stain field inventory](https://github.com/CultureBotAI/EdgeMech/pull/619)

For 69 of the 70 DOI-bearing paths the literal DOI has an exact indexed MED correspondence. One has an external acquisition identity bound to its individual raw reference item. The original literal remains visible. The compilation is the Barberán et al. phenotype compilation. An identifier or a collection record alone cannot establish the original paper's method, the strain-specific claim or the assessor's reading extent. The comparison added zero scientific reviews. [Literal identifier and source-item checks](https://github.com/CultureBotAI/EdgeMech/pull/699)

## Replay

Use the checked private input directories with their original layout, the September census directory, Python 3.13 and a private output directory. Supply the enrolled operator canary ordinal. The reader opens the deployed #711 `authored-bacdive-citation-replay-20261210/final/index-full.json` (SHA-256 `255496781032882de66f962c3df0b7bfe605629bb538fdd433d8101d7698dc2f`) and reads each enrolled report from that same directory.

```sh
set -eu
reader=scripts/adhoc/reconcile_authored_morphology_fields_20261210.py
python "$reader" --evidence "$EVIDENCE" --census "$CENSUS" \
  --ordinal "$PILOT_ORDINAL" --output "$OUTPUT/pilot.json.gz"
shasum -a 256 "$OUTPUT/pilot.json.gz"
python "$reader" --evidence "$EVIDENCE" --census "$CENSUS" \
  --pilot "$OUTPUT/pilot.json.gz" --output "$OUTPUT/full.json.gz"
```

The pilot reopens one exact signed Gram row, its matching raw observation, the reference item and the literal DOI span. The full command requires this pilot's SHA-256 and checks it against the same row in the completed output. All strain, occurrence and paper associations remain in the private operator files.

| Output | Bytes | SHA-256 |
| --- | ---: | --- |
| One original | 1,602 | `9b2c48314e0ce470fb324db9e0e7787569f821109df3ef254fe90fd593e552c5` |
| Full | 23,552 | `c2622bf10258d62dd52afac1b2a9e468326af212e6304001b73850ba489aaf42` |
