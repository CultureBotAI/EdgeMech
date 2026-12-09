# Eight September taxon crosswalks on four MicrobeDecoder records

Eight individual nonblind assessments found that the released taxon crosswalk selects the wrong organism. The original numeric and GOLD source fields generated separate occurrences. Each pair has its own release IDs, producer rows and two six-axis assessments. The four assembly links on the same records served as identity controls. [EdgeMech #470](https://github.com/CultureBotAI/EdgeMech/issues/470)

| Original ordinals | Native CSV record | Accepted source species | Numeric target | GOLD organism in the source | Inspected paper |
|---|---:|---|---|---|---|
| 7,682,711 and 7,682,712 | 15,348 | *Xanthomonas boreopolis* | 1478 | Go0009442 | [Reclassification, indexed abstract](https://doi.org/10.1099/ijsem.0.006865) |
| 7,750,708 and 7,750,709 | 15,362 | *Afipia carboxydohydrogena* | 707183 | Go0001315, folded to 707183 | [Reclassification, indexed abstract](https://doi.org/10.1099/ijsem.0.006865) |
| 7,779,193 and 7,779,194 | 20,527 | *Parundibacterium terreum* | 1192831 | Go0022704 | [Original description, indexed abstract](https://doi.org/10.1099/ijs.0.043927-0) and [Validation List, Table IT1](https://doi.org/10.1099/ijsem.0.006989) |
| 7,961,830 and 7,961,831 | 20,503 | *Affinundibacterium amnicola* | 1114951 | Go0014597 | [Original description, indexed abstract](https://doi.org/10.1099/ijsem.0.002422) and [Validation List, Table IT1](https://doi.org/10.1099/ijsem.0.006989) |

The DOI passages establish the name and type-strain context of each source organism. The NCBI assembly reports and frozen taxonomic lineages identify the conflicting target. The papers provide partial evidence for assessing the crosswalk. They do not directly compare its two graph identifiers. All eight claims are contradicted as stated. Biolink 4.4.2 permits a symmetric `close_match` between semantically similar concepts. The distinct lineages make that relation incorrect for these pairs. [Biolink 4.4.2](https://github.com/biolink/biolink-model/blob/v4.4.2/biolink-model.yaml)

Both endpoint identities and their `OrganismTaxon` categories agree with the corresponding nomenclature, taxonomy or GOLD declarations. Selecting those object nodes for these particular subjects is the error. GOLD Go0022704 labels strain MH30360, while its numeric cross-reference labels strain 83457. Their strain-level equivalence remains unresolved. Go0009442 describes a strain while its numeric cross-reference identifies a species.

All eight assertions faithfully carry the selected source field through the producer into the release. Four follow a numeric field. Three retain their GOLD object. The fourth GOLD assertion records the original GOLD identifier and folds it to NCBITaxon:707183. Each source CSV also contains a conflicting `NCBI_Species` text value. The four source-strain BacDive records contain 16 distinct raw DOI mentions in context, counted once per source record. They recur across the paired occurrences and provide no evidence for the erroneous target. Scientific, calibration and production credit each remain zero.

## Reproduce the private assessments

Set `EVIDENCE` to the private evidence root, `KG` to the pinned KG-Microbe checkout, and `EDGE_PYTHON` to the EdgeMech interpreter. Supply a fresh `OUT` directory. Run the folded GOLD case and verify its saved case and readback before running all eight.

```bash
set -e
umask 077
mkdir -m 700 "$OUT"
export PYTHONPATH=src
tool=scripts/adhoc/assess_eight_taxon_crosswalks_20261209.py
args=(
  --evidence "$EVIDENCE"
  --projections "$EVIDENCE/microbedecoder-four-source-crosswalks-20261209"
  --native "$KG/data/raw/database.csv"
  --model "$EVIDENCE/alpha-glucosidase-7526/biolink-v4.4.2.yaml"
)
"$EDGE_PYTHON" "$tool" "${args[@]}" --phase canary --out "$OUT/canary"
(cd "$OUT/canary" && shasum -a 256 -c <<'HASH'
999a140f8421a70631ed8642d5b988e1d8a3c61b667c301ab9d91f3f688d0b2a  7750709/assessment.json
ab870fc12e82228f2f50a9c0e9c221ca762e32aec0ca0fa54e3906276335e5c6  readback.json
HASH
)
"$EDGE_PYTHON" "$tool" "${args[@]}" --phase full --out "$OUT/full"
(cd "$OUT/full" && shasum -a 256 -c <<'HASH'
38c780a7eac78f63d370283ee1d0097cf70aab67c1ecaaecf94b6388e1c57f9e  readback.json
HASH
)
```

Each private ordinal directory has the original assertion, both node records, producer route, categorical decisions, source-strain DOI pointers and short located passages. The separate readback identifies the exact saved bytes. The historical flag covers only the four inventories checked by the frozen lookup.
