# Literal BacDive DOI inventory at the 230-original cutoff

The September BacDive roster contains 84,671 distinct literal keys and 231,355 DOI mentions. The December 11 M1 join checked the number of reference and bibliography mentions for every key against the retained raw Parquet table. Each row carries its raw role counts, strongest role, dated field-map status, authored original identifiers and source-text extent.

| Strongest available link | DOI keys | Raw mentions across all roles |
| --- | ---: | ---: |
| Mapped in the field inventory or directly linked to an authored original | 3,367 | 113,421 |
| Additional raw field link | 32 | 5,193 |
| Additional unlinked reference | 2 | 16,071 |
| Bibliography only | 35,010 | 50,410 |
| Registered StrainInfo datasets | 46,260 | 46,260 |
| **Total** | **84,671** | **231,355** |

The family field inventory supplied 3,362 qualified keys and four alternative-only keys. Five authored originals shared one additional literal field DOI, the Lewin publication. The final 3,367 comprise 3,363 qualified and four alternative-only keys. Here “qualified” describes evidence for field attribution. The raw table has one reference mention for Lewin. The 230-original index supplies 134 direct bindings from 133 originals to 36 literal DOI keys, including the Lewin key. Task101 added a binding to a previously mapped key.

Of the 38,411 non-dataset keys, 38,408 had recorded abstract, summary or local-text evidence. One additional work had a secondary-index abstract, and two had only metadata or material outside the relevant text. Their mention counts were 185,082, one and twelve, respectively. All four alternative-only keys had recorded text. The data inventory accounts separately for 46,260 registered dataset identifiers. Scientific review and historical source fidelity require their own evidence.

The comparison uses #881's frozen per-key roles, #898's dated field-map TSV, the authored literal field DOI column and the two residual text sets. The authoritative source split is 173,899 reference mentions and 57,456 bibliography mentions. The code checks the persisted Lewin control before writing the complete per-key output. Full private report SHA-256 `b398303e30341b3f1af826a2d0b7f72a98567a7b03ec3c5a4f3c502e5587a6f8`.
