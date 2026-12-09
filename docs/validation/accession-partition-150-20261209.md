# BacDive accession citations in release partition 150

For 19,352 of the 20,000 eligible release occurrences between ordinals 3,000,001 and 3,020,000, a structured culture-collection accession leads to a BacDive record with a bibliographic reference. Every row in this partition lacks an explicit BacDive locator. This adds 19,352 distinct occurrences to the known 4,346,068 with a bibliography through an explicit BacDive strain locator. Other partitions still require accounting. [Explicit-locator population](https://github.com/CultureBotAI/EdgeMech/pull/316)

| Measure | Occurrences |
| --- | ---: |
| Release rows with a supported accession on an endpoint | 19,639 |
| Unique exact accession matches | 19,578 |
| Ambiguous matches left unresolved | 61 |
| Unique matches with record-level bibliographic DOI candidates | 19,352 |
| Occurrences with a publication reference on the collection field itself | 1,874 |
| Occurrences with a strain endpoint outside the supported accession syntax | 361 |

The collection-field count can include a DOI or a PMID. An accession connects a release endpoint to a particular strain record. A paper’s applicability to the edge claim still requires reading and assessment. The report and its independent reader each record zero scientific or production credit.

The M1 run used the factored launcher from the reviewed M5 candidate. It consumed the original accession index (SHA-256 `eed7c10103e5c81929520d6d0e06d75294d6505e32376bc94eca7f8fd1c8c4bc`) and the previously verified source receipts. After checking their hashes against the preserved M5 records, M1 ran one real partition, reopened its 19,639 detailed occurrence rows, and reconstructed all 55,210 shared provenance objects. The KACC 16954 control reproduced its independently inspected release and citation bindings. [KACC case](https://github.com/CultureBotAI/EdgeMech/pull/329)

| Persisted file | SHA-256 |
| --- | --- |
| Original index-build receipt | `69eef0400fa74ef9b772cfc229bbe0e5856f8b6ff6e05e30fe505a4d4ce555d7` |
| Original index readback | `98ad1d47a0dea8fc40109adb8e5e36c18319200ca49528fd0a4c6c056d031c4b` |
| Partition 150 private report | `f2ec888167d403ac20f3eaa59407e14d7d14e05fa402596c59cd1203036a8089` |
| Partition 150 private readback | `76bd21f7cfeadf0f59a33a985fb89610f4c57bf3d84fe60a2c85f78de143991e` |

The original three M5 attempts used earlier output representations and stopped at the cumulative output-size limit. The final representation fits the same limit. The full occurrence data and source records are private. [Factored format and reproduction command](release-accession-factored-20261209.md)
