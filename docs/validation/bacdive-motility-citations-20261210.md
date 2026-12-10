# Field-linked citations for September BacDive motility assertions

**6,757 of 14,422 eligible motility assertions have a typed DOI on at least one reference item owned by a matching raw observation.** There are 2,824 distinct such DOI keys. The September graph's publications field points to the subject's BacDive strain page on every selected row.

| September object | Eligible originals | Matching field with DOI | Matching field without DOI | No matching source field | Distinct field-linked DOIs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Motile, METPO:1000702 | 5,781 | 3,060 | 2,608 | 113 | 1,297 |
| Nonmotile, METPO:1000703 | 8,641 | 3,697 | 4,944 | 0 | 1,565 |
| **Both signs combined** | **14,422** | **6,757** | **7,552** | **113** | **2,824** |

The predicate is `biolink:has_phenotype` and the primary source is `infores:bacdive`. Each of the 14,173 released subjects identifies one frozen BacDive record. The full source eligibility receipt records zero excluded ontology rows for this producer. The 249 subjects represented by both released signs also have both raw signs. Across the two signs, 1,526 original occurrences have multiple matching raw observation items. The unit in the table is a physical release occurrence.

The reader follows the exact signed `Morphology → cell morphology → motility` field through its parent item's reference IDs within its own strain record. It supports singleton and list layouts. A typed reference DOI counts only when that reference ID resolves to one item in the same record. All matching observations here had explicit, resolvable reference IDs. There were 6,834 matching field-to-reference bindings carrying a typed DOI and 9,075 without one. A total of 5,999 bindings had a nonempty PubMed value. Among the 113 other occurrences the raw cell-morphology items lacked the motility field altogether. The comparison leaves other potential inputs to the historical producer open.

For 2,881 originals, a direct key also appears in that strain's bibliography. Among the 7,665 originals without a direct DOI, 3,316 have record bibliography DOIs, 7,580 have a typed DOI on some reference item, and all 7,665 have a BacDive record-version DOI. These categories overlap. The report measures citation attachment. Article reading, strain-specific support and assessment totals use separate evidence.

## Reproduction

Run `scripts/adhoc/count_bacdive_motility_citations_20261210.py` with the frozen original September TSV (`--edges`), producer eligibility census (`--baseline`), enrolled eligible per-edge lookup (`--lookup`), raw BacDive strain JSON (`--raw`) and DOI catalogue (`--catalogue`). Write to a private pilot path with `--out`. Reopen that result and use it as `--verified-canary` with a separate full output path. The reader rehashes both complete release and raw inputs, resolves the catalogue from the verified bytes, and recomputes the pilot before publishing the group. Aggregate counts are public. The source item paths, keys and per-occurrence readbacks reside in the private result.

| Private artifact | SHA-256 |
| --- | --- |
| One original | `62a34b27aa57c6b5acedaff1c37e0bef9b43da87f36fd34cfe97a56d1205b873` |
| Complete selected cohort | `cb3c46aec7d4968d69aec83297ea3b530ea2dde5f22527f406680d7901c06a34` |
