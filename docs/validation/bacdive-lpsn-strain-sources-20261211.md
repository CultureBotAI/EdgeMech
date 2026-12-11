# September BacDive strain-to-LPSN nomenclature sources

The lookup binds 62,096 eligible BacDive subclass originals to their physical producer rows, raw strain records and frozen LPSN GSS name records. The eligible triples span 62,096 distinct strains and 20,317 LPSN targets. The two physical members have identical populated columns for every original. The replay checks the selected eligibility bit, archived raw-file guards and each referenced LPSN cache object. Its private output carries the original ordinal, occurrence ID and row digests.

Every original uses the BacDive species field and one unique raw field reference to the LPSN database article. The archived resolver returns 60,983 names directly, redirects 940 and retains the original identifier for 173 noncurrent records. The output keeps the input and resolved name records, the complete path and the independent raw BacDive DOI occurrences. The latter include 129,523 reference mentions, 54,027 bibliography mentions, 62,096 version identifiers and two untyped candidates.

The accepted or retained target's LPSN record has a top-level publication citation for every original. The cache labels 34,882 originals' citations effective and 27,214 effective and valid. It supplies a publication DOI on 45,316 originals and a PMID on 36,097. Each of those identifiers also appears in a physical LPSN publication endpoint for the same target. Separate IJSEM-list DOIs occur on 57,979 originals. Emendations retain their own positions and citation fields. A bibliographic description does not establish inspection of a protologue or verification of its assertions.

| DOI role at the LPSN endpoint | Distinct values | Present in the 84,671-key BacDive roster | Outside that roster |
|---|---:|---:|---:|
| Top-level publication | 14,466 | 11,471 | 2,995 |
| IJSEM list | 537 | 0 | 537 |

The two LPSN DOI sets are disjoint in this population. Roster overlap measures identifier reuse across sources. The field reference remains the database citation. This source-preparation output adds zero scientific assessments.

Run the source reader with the frozen checkout, historical archive directory, selected scope directory, prior LPSN publication report and the enrolled pilot ordinal from the private handoff. The full invocation requires the verified single-original file. Lookup of an individual original from the checked compressed product uses the following command.

```sh
python scripts/adhoc/read_bacdive_lpsn_strain_sources_20261211.py \
  --full "$FULL" --ordinal "$ORDINAL" --out "$PRIVATE_OUTPUT"
```

Omit the ordinal and supply `--roster "$TYPED_ROSTER"` to reproduce the private aggregate and outlier controls. The historical guards identify the frozen bytes at transform boundaries. They do not attest individual file opens at build time.
