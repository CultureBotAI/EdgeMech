# September signed Gram assertions across all producers

All 188,809 eligible originals whose predicate is `biolink:has_phenotype` and whose object is either the positive or negative Gram term fail the strict Biolink 4.4.2 domain and range. All 188,809 meet the KG-Microbe class-level allowance for both endpoints. The September graph has 93,409 distinct subjects in this selection. The exact eligibility bitmap excludes zero matching rows. The comparison adds 173,194 structural results beyond the 15,615 BacDive originals in [#616](https://github.com/CultureBotAI/EdgeMech/pull/616).

| Released primary source | Positive | Negative | Total |
| --- | ---: | ---: | ---: |
| BacDive | 6,320 | 9,295 | 15,615 |
| BactoTraits | 1,851 | 2,169 | 4,020 |
| GTDB MetaTraits | 31,720 | 25,648 | 57,368 |
| Madin et al. | 13,353 | 17,299 | 30,652 |
| MetaTraits | 45,288 | 35,866 | 81,154 |
| **All five** | **98,532** | **90,277** | **188,809** |

Each subject resolves to one original node of category `OrganismTaxon`. Each signed Gram term resolves to one node carrying `OntologyClass|PhenotypicQuality`. The slot requires `BiologicalEntity` and `PhenotypicFeature`. All five producers have zero missing or ambiguous endpoint identities, zero strict passes on either side, and zero cases outside the project allowance. That allowance permits an `OrganismTaxon` to bear a suitably categorized METPO phenotype class. The release manifest records a dirty generating checkout, so the project result describes how the pinned rule applies to these rows. Individual scientific assessments, calibration admissions and production admissions each increased by zero. [Biolink 4.4.2](https://github.com/biolink/biolink-model/blob/v4.4.2/biolink-model.yaml) · [KG-Microbe project check](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/.claude/skills/kg-model-review/kg_model_review.py#L224)

## Private replay

From the locked EdgeMech environment, set `KG` to the data checkout holding the September release and schema, `BASE` to the KG release-base checkout at `1408e7099d039026d7611c240938d8e177753406`, and `SCOPE` to the verified selected-scope manifest and bitmap directory. Supply the private BactoTraits original lookup, endpoint lookup and signed #616 result. Both runs authenticate the complete original edge and node members. Each row retains its own ordinal, source, original row digest and occurrence ID, including when different producers emitted the same triple. The full run compares all BacDive occurrence IDs and their individual model outcomes to #616.

```bash
set -eu
script=scripts/adhoc/audit_all_signed_gram_models_20261210.py
inputs=(--kg "$KG" --release-base "$BASE" --scope "$SCOPE" --lookup "$LOOKUP"
        --endpoint-lookup "$ENDPOINTS" --bacdive "$BACDIVE_616")
python "$script" "${inputs[@]}" --output "$OUT/pilot.json.gz"
printf '%s  %s\n' 38590ca4a54a04c047b0b5584c34794a49e5bc2d7cd0df139d728f836752981a "$OUT/pilot.json.gz" | shasum -a 256 -c -
python "$script" "${inputs[@]}" --verified-canary "$OUT/pilot.json.gz" --output "$OUT/full.json.gz"
printf '%s  %s\n' 98b891789b0b58b6f9299c20489cd3824d6d11b2a0e321605c6a515342cffc76 "$OUT/full.json.gz" | shasum -a 256 -c -
```
