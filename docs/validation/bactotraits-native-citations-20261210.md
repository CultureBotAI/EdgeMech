# BactoTraits source-record citation coverage

The September release contains 87,856 eligible BactoTraits occurrences. The native source route identifies a strain record with a typed reference or bibliography DOI for **46,672 previously uncovered occurrences**, involving 5,245 distinct BacDive records. Their 19,619 distinct literal DOI keys include 5,245 matching the established StrainInfo dataset identifier pattern. These counts measure bibliographic leads and add zero scientific reviews. [DOI resource types](https://github.com/CultureBotAI/EdgeMech/pull/688)

| Source disposition | Eligible originals |
| --- | ---: |
| Native property and strain record verified | 46,672 |
| Strain identity unresolved under the exact checks | 40,003 |
| Ambiguous native row or property column | 1,104 |
| Property mapping outside the verified vocabulary | 77 |
| **Total** | **87,856** |

The reader separately checks exact positive or negative Gram observations and rod-shape observations where the candidate record and selected property agree. It found 3,605 originals with a matching field and a unique citation item for each contributing raw observation. **3,604 originals** link to a typed DOI on the field-owning item, with 383 distinct field-level keys. One original has a bound reference without a typed DOI. Another 147 originals have an absent or discordant raw value. The other 84,104 have unchecked field attribution. Scientific support for an observation and assessor reading depth require separate evidence.

## Reconcile the two earlier union scopes

Each addition is a distinct eligible September physical ordinal. Every qualifying original has source BactoTraits, a numeric NCBI taxon subject, a METPO object and an empty publications field. The prior graph/explicit-BacDive partition put all 87,856 BactoTraits originals outside its covered routes. These endpoint types also exclude the earlier simple and compound collection-accession and assembly routes. The named later MetaTraits and GTDB additions belong to other producers. [Prior graph and accession routes](https://github.com/CultureBotAI/EdgeMech/pull/398) · [Assembly additions](https://github.com/CultureBotAI/EdgeMech/pull/472)

| Prior scope | Prior covered | BactoTraits increment | New covered | Outside named routes |
| --- | ---: | ---: | ---: | ---: |
| Earlier validated intake through #484/#485 | 4,571,856 | 46,672 | 4,618,528 | 11,426,224 |
| Later verified strain-endpoint route through #491 | 4,571,857 | 46,672 | **4,618,529** | **11,426,223** |

The denominator is 16,044,752 eligible originals in both rows. The single original separating these baselines is 2,549,277. Its independent GTDB assembly/strain endpoint leads to a strain bibliography. The donor of the historical species-level observation remains unresolved. The reader reopens the earlier intake and the later independent receipt and verifies that this original occurs zero times in the BactoTraits population. [Earlier increment](https://github.com/CultureBotAI/EdgeMech/pull/484) · [Later increment](https://github.com/CultureBotAI/EdgeMech/pull/491)

## Look up one original

The optional native path requires the frozen BactoTraits CSV, METPO sheet, consumed BacDive taxon crosswalk, complete producer table, archived configuration and raw BacDive array. The reader checks their SHA-256 digests. It checks the complete producer projection against the physical release row and requires a unique native row and contributing property column for the released taxon and METPO term. Terms with ambiguous mappings and unverified alternative mappings are withheld. The selected BacDive ID must resolve uniquely. The native binomial and every literal native deposit token must agree with the raw record, and at least one token must uniquely identify that record across the raw array. This conservative comparison can withhold true synonyms and incomplete deposit lists. The named historical mixed-strain identity was withheld across all 21 occurrences for which the native candidate was recoverable. [Archived mixed-strain incident](https://github.com/CultureBotAI/EdgeMech/issues/130)

The ordinary lookup retains the native source line, column, row digest, deposit evidence and citation records under `bactotraits_native`. Direct release locators and their bibliographic records keep their original scope. The source record may contain reference, bibliography or version DOI mentions. The field output retains only typed reference DOI keys resolved on the observation's own unique item. If supplied, the established DOI census and PMID dispositions annotate typed mentions on both routes. The batch companion reuses the same lookup and writes compact original-level rows. It checks the complete September merged-edge member, eligibility, source-population count, original identities and the canary row.

```bash
lookup=scripts/adhoc/lookup_release_bacdive_citations_20261209.py
batch=scripts/adhoc/measure_bactotraits_native_citations_20261210.py
inputs=(--census "$CENSUS" --scope "$B/selected-review-scope-v1" --catalog "$B/doi-full.sqlite" --verifier-receipt "$B/doi-full-readback-v2.json")
python "$lookup" "${inputs[@]}" --bactotraits-root "$KG" --ordinal 160219 --out "$OUT/ordinary-native.json"
inputs+=(--kg-root "$KG" --evidence "$B" --ordinary-pilot "$OUT/ordinary-native.json")
python "$batch" "${inputs[@]}" --out "$OUT/canary-two-baselines.json.gz"
python "$batch" "${inputs[@]}" --pilot "$OUT/canary-two-baselines.json.gz" --out "$OUT/full-two-baselines.json.gz"
```

Use an owned private output directory. The ordinary canary retained seven literal mentions, comprising five reference DOI mentions, one separate bibliography mention and one record-version DOI. The registry or publication role of a DOI on some other item cannot establish the source for the selected observation.

| Reopened private output | SHA-256 |
| --- | --- |
| Ordinary one-original lookup | `37ef3b4e7157b6e0e189265e7d906fc8350443b5937cc073884ec0f51497049f` |
| One-original batch canary | `1f397c1ecd1b9ad35f7afb2d80d6c65ff33419f8d48c7c418fcce8ea6a3d12e0` |
| All 87,856 source occurrences | `e06226a43d651346f642fa2a2b84357fb9fdb5ee201262d7d4bfe459d31963d8` |
| Ordinary case with both DOI and PMID identity inputs | `22ffa6a7752cfb4a95fe2f1bb2b88203d90b3fde1b522aa38f72963f1ef36bab` |

The annotated lookup checked all six typed citation mentions under the original eligibility status. Three received an exact MED identity, two a registry identity and one a StrainInfo dataset classification. The record-version mention retained its original role.
