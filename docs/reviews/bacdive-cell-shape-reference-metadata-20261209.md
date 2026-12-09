# Bibliography available for the 8,454 BacDive cell-shape occurrences without a field-linked DOI

All 8,454 eligible occurrences have a matching cell-shape field with a uniquely resolved BacDive reference. None of the attached entries has a named PMID field, an explicit PMID token, or a recognized PubMed record URL. Thirty occurrences provide a title field. They reduce to **two distinct title strings**, so two title checks cover the free-text lookup leads. Their publication identity is unverified.

| Original fields on the attached reference | Distinct entries in raw records | Lookup available |
| --- | ---: | --- |
| `@id`, `authors`, `catalogue`, `doi/url` | 8,216 | The URL points to the Pasteur collection catalogue. |
| `@id`, `authors`, `doi/url` | 234 | The URL points to the Korean Collection for Type Cultures. |
| `@id`, `authors`, `title` | 1 | Searchable title with an author field. |
| `@id`, `title` | 29 | One repeated title, with no author field. |

The 8,433 occurrences with a collection URL and 30 with a title overlap at nine occurrences. This gives 8,424 with only a collection URL, 21 with only a title, and nine with both. The selected occurrences span 8,417 raw strain records. Their 8,510 field-reference links select 8,480 distinct reference objects, identified by original record and JSON pointer. Those objects carry 8,219 distinct BacDive reference IDs. Each `@id` identifies an entry in the BacDive bibliography. The `doi/url` values in this subset are collection links. Neither field supplies a paper identifier here. There are no journal or year fields on the selected entries.

The original field-citation tally remains 7,111 eligible occurrences with a literal bibliographic DOI, representing 2,919 distinct DOIs. No online resolutions or scientific reviews were performed. A future reviewer can check the two title strings once each and retain the original field-reference pointers when a publication is independently identified. Any paper reached through a collection record likewise needs separate bibliographic and scientific verification.

## Reproduction

Run `scripts/adhoc/summarize_bacdive_shape_reference_metadata_20261209.py` with `--source` pointing to the complete shape-link output, `--raw` to the pinned `bacdive_strains.json`, and `--output` to a private JSON receipt. The helper verifies the immutable input hashes, then follows only the selected morphology fields and their unique reference pointers. It counts exact title strings without emitting them. PMID screening accepts positive ASCII numbers up to eight digits in named PMID fields, explicit PMID labels, or canonical NCBI PubMed URLs.

The saved canary used `--ordinal 3061035`. An independent streaming JSON read recovered its four reference fields, collection URL host and zero PMIDs. Reopening the aggregate confirmed its SHA-256 was `630816eaf2cc19bb1ad83d2ebfcebe231006c9b4a4543cff207a6829d640724b`. Using the same command without the ordinal produced full aggregate SHA-256 `e882e5980287aded3527be83fe75c7c6f8ca00f0911f9d91d55f9a3f62bea245`. The independent count from the original occurrence sidecars agreed on all 8,454 occurrences, 8,510 links, 8,480 reference pointers and 8,219 reference IDs.
