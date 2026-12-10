# MicrobeDecoder source-row citations for the 43 originals without a direct BacDive locator

Of the 167 individually reviewed September originals, 43 lacked an explicit BacDive locator under the released subject, object and publications lookup. Nineteen of those 43 point to 11 distinct records in the pinned MicrobeDecoder CSV. Eighteen originals yield 56 original–acquisition DOI pairs across 10 distinct raw BacDive records. The remaining original has a documented strain mismatch and no verified replacement. The other 24 have no locator for this CSV. [Direct lookup, #711](https://github.com/CultureBotAI/EdgeMech/pull/711)

| Source or citation measure | Count |
|---|---:|
| Distinct record-wide acquisition DOIs | 27 |
| Already among the 192 acquisition DOIs from direct release locators | 8 |
| Additional to that specific 192-key population | 19 |
| Distinct StrainInfo deposit identifiers, counted separately | 9 |
| Raw DOI appearances, counting each selected original separately | 49 reference, 26 bibliography, 18 BacDive version |

Together these two routes yield typed acquisition leads for 142 of 167 originals and 211 distinct acquisition DOI keys. The separate collection-accession study uses different identifiers. The 19-key increment above compares only with the direct lookup. These are bibliographic leads. Their presence confers no claim-specific evidence, paper-read, assessment, calibration or production credit. [Separate accession analysis, #712](https://github.com/CultureBotAI/EdgeMech/pull/712)

The source reader verifies each eligible physical release row and follows the full content hash and one-based CSV data-record number. It uses a CSV parser for embedded newlines and reads the literal BacDive_ID cell. The output keeps that reported number, the raw record indices it selects, the citation owner used, and each literal DOI's item pointer and role. Version and dataset identifiers remain separate from paper acquisition. The CSV, September release, and retained BacDive download are independently pinned. Current online record contents were outside this check.

Two corrections matter when reproducing this result. Row 339 reports BacDive 13192 and the documented citation owner is 13191. Row 1084 reports 411 and the owner is 408. Row 16674 reports 167350 and its references are withheld because the strain conflicts. Source-row bibliography witnesses from earlier work are reused for the named source strain, including other occurrences pointing to that same CSV row. For original 8289997 the reader follows the reported ID 63; the separate S-877 preparation also records a deposit link to this record. [Strain corrections and withheld record](https://github.com/CultureBotAI/EdgeMech/pull/442) · [Native-row citation supplement](https://github.com/CultureBotAI/EdgeMech/pull/446) · [Eight individual crosswalks](https://github.com/CultureBotAI/EdgeMech/pull/471)

Run the private lookup with a directory containing the enrolled reports and catalogue, the frozen manifest/Parquet directory, the actual MicrobeDecoder CSV, and its pinned join policy. Select a fresh private output directory. The single-case and full invocations use the same program and upstream inputs.

```sh
reader=scripts/adhoc/authored_microbedecoder_record_citations_20261210.py
set -- --source-root "$B" --census "$CENSUS" --database-csv "$DATABASE_CSV" --join-policy "$JOIN_POLICY"
uv run --frozen python "$reader" "$@" --ordinal 7773545 --out "$PRIVATE/canary.json"
uv run --frozen python "$reader" "$@" --out "$PRIVATE/full.json"
```

The pilot resolved CSV record 19969 to BacDive 16832 and raw index 16695, with 18 acquisition keys. Its stored row was identical in the 43-original result. SHA-256 is `cdb242d317e26495cedb6e31acd7a4f40dd7fc693cf252306ddb620ae9048af5` for the 14,760-byte pilot and `2f70b936cce43de680e5c3cffd631afeaccaa84bc05ff474f7bf023a2ea8f5bf` for the 82,397-byte full result. Each file reopened with mode 0600.
