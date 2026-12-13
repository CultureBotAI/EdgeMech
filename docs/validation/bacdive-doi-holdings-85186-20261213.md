# Local publication availability across the BacDive DOI roster

The September release comparison uses 85,186 publisher-inclusive DOI keys. A stock M1 catalogue captured on December 13, 2026 contained 1,472 records. Its snapshots before and after the object audit matched byte for byte. The local audit ran at 21:28:45–21:28:50 UTC, after the Barberán control reproduced the 141,076-byte XML.

| Exact DOI measurement on M1 | Result |
| --- | ---: |
| Work keys with verified publication bytes | 89 |
| Work keys with a verified abstract | 38 |
| Work keys with a verified PDF or full text | 63 |
| Matching publication records with verified bytes | 111 |
| Work keys outside the literal 84,671-key roster | 515 |
| Exact catalogue DOI matches among those 515 | 0 |

The table counts a work key once in each applicable category. Multiple records can carry the same DOI. A work can have both a verified abstract and a verified body. The catalogue comparison uses typed DOI identifiers and may miss records accessible through another identifier. Local availability measures access; case-specific personal reading has its own ledger.

The 63 body-bearing keys were linked to 74,339 qualified source-field original/DOI pairs. Of these, 74,194 were outside the 1,101-original combined census used for the join. One compilation, `10.1128/msphere.00237-17`, accounts for 58,566 of those outside pairs. The other works account for 15,628. These are counts of pairs; a release original can cite multiple papers.

For comparison, the saved M5 audit at 06:09 UTC on December 12 had 35 body-bearing keys. At the newer census cutoff, 23 works apart from the compilation had qualified fields. They account for 2,027 field pairs outside the documented M5 public cohort and 2,013 outside the combined cohort. The host availability and case membership have different observation dates.

## Reproduce the per-key table

The input work TSV has a normalized `doi` column with one distinct key per row. Use the stock catalogue snapshot that accompanied the object audit, the audit JSON with its per-record object checks, and the full roster. Keep the authenticated acquisition metadata and source files in private storage.

```sh
python scripts/adhoc/tabulate_bacdive_doi_holdings.py --works "$WORKS" --catalog "$CATALOG" --audit "$AUDIT" --only-doi 10.1128/msphere.00237-17 > pilot.tsv
python scripts/adhoc/tabulate_bacdive_doi_holdings.py --works "$WORKS" --catalog "$CATALOG" --audit "$AUDIT" > by-doi.tsv
gzip -n -c by-doi.tsv > by-doi.tsv.gz
```

To reproduce the pair counts in DuckDB, place the signed 25-column citation table at `coverage.tsv.gz` and the dated M5 stock audit at `m5-audit.json` beside `by-doi.tsv`. Verify their SHA-256 digests, respectively `4f6529c779e72fa9e0b413a8a6ab0c561415169120a1f7d5565c4be8a8992b52` and `ac55675ff78bd9e60ebf332c37d01a2a5810cb4284ccf368ab3b21c7e147e9d4`. Run `duckdb -bail -csv < /path/to/scripts/adhoc/count_bacdive_held_field_pairs.sql` from that directory. The 1,101-original census contributed 1,012 originals after the predicate exclusion. The corresponding public M5 cohort contributed 783.

In this run the pilot returned one verified body. The full output had the same row for the control. Its deterministic gzip SHA-256 was `8046eda1b83ac8c0d93cd27788beab7654788856217f306d05b6df40c7e1144d`. The source roster SHA-256 was `58a3b019ad874e7cc8e06ec13d6d42671fdde1b0aafe80ff7ffc4265357c5625`, the catalogue SHA-256 was `16699a2308ce0282914e7c712918afd3b1b3744e233b20327ede191ad002c00b`, and the stock object audit SHA-256 was `f6d71ce7a8ca99998f1e76001bcb97c563f7c1b921d1a30b85dc097bc64b00d6`. The tabulator checks the audit's selectors, object digests, kinds and sizes against the catalogue and preserves separate counts for unverified and unchecked publication records.
