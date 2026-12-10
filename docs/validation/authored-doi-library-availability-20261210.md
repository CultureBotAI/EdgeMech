# Which source documents are available for the 167 reviewed originals?

The 167-original replay found 192 distinct acquisition DOIs on 124 originals with explicit BacDive locators. All 192 have a bibliographic identity. At the December 10 M1 stock snapshot, 38 had a verified PDF or full-text object, 12 more had an abstract as their strongest verified representation, and one additional DOI matched a structured metadata object. The remaining 141 had no match through the catalog identifiers and structured metadata formats tested here. [Reviewed citation replay](https://github.com/CultureBotAI/EdgeMech/pull/711)

| Strongest matched representation per DOI | M1 stock, 14:35 UTC | M1, 10:49 UTC | M5, 10:52 UTC |
| --- | ---: | ---: | ---: |
| PDF | 34 | 34 | 26 |
| Full text in another format | 4 | 4 | 1 |
| Abstract | 12 | 10 | 13 |
| Structured bibliographic metadata only | 1 | — | — |
| Catalog record only, bytes unavailable | 0 | 0 | 8 |
| No match within the stated routes | 141 | 144 | 144 |
| Total acquisition DOIs | 192 | 192 | 192 |

The two earlier inventories matched exact DOI identifiers and tested publication and supplement bytes. Their M1–M5 union matched 48 DOIs with bytes, all present on M1. The 14:35 M1 check used the saved stock list, compared matching canonical records and checked objects by SHA-256 and length. It also recognized concordant PMID/PMCID identifiers and article-level records in locally held PubMed XML, JATS, Europe PMC MED JSON, Crossref and OpenAlex JSON. References embedded in those works were excluded. The larger matching scope affects comparisons over time. Arbitrary private notes, unrecognized data formats, other identifier schemes and article PDFs outside the catalog were outside this check. Availability on M1 alone does not establish Drive publication.

Counting overlapping representations on M1 gives 34 DOIs with a PDF, 4 with another full-text object, 29 with a separately identifiable abstract, 24 with structured bibliographic metadata and 1 with a supplement. The four XML article bodies each carry an identifiable abstract: three in direct JATS and one in a PMC OAI-PMH GetRecord wrapper. An abstract embedded only in a PDF was outside the abstract count. The 192 include 188 keys with exact MED identity only, one with both an exact MED identity and an item-specific external acquisition alias, and three with an exact registry identity only. [Identifier census](https://github.com/CultureBotAI/EdgeMech/pull/688)

Of the 192 DOIs, 154 occurred only in record bibliography, 10 only in a reference entry, and 28 in both roles. There were 308 bibliography and 387 reference incidences after joining acquisition identities across originals. The 43 originals without explicit BacDive citation locators remain in the 167 denominator. The separate accession replay has its own scope. All 124 other originals had at least one record-wide citation with a PDF or full text. A source shared across many records can account for that result.

## Two original-level checks

- Original 7,171,022 had bibliographic metadata and a prior access record at assessment. Its seven acquisition DOIs resolve to six with no matching local object and one available full text, the LPSN database article. The latter establishes availability of a nomenclature source. Source follow-up should first identify the publication associated with the actual field. [Assessor access](https://github.com/CultureBotAI/EdgeMech/pull/586) · [LPSN article](https://doi.org/10.1099/ijsem.0.004332)
- For original 4,381,744, the first morphology observation in BacDive 140403 names reference 43493. The verified source read for PMID 28867002 reached the abstract after a publisher HTTP 403. Both dated libraries and the later M1 check held an abstract. The article body is a candidate for checking the recorded strain designations and the extent of the morphology observation. The second morphology field separately names the CIP catalogue, reference 118212, which has no typed DOI. [Primary publication](https://doi.org/10.1099/ijsem.0.002139) · [Field-specific identification](https://github.com/CultureBotAI/EdgeMech/pull/699)

This inventory adds zero authored assessments, scientific, calibration or production credit.

## Offline replay

Use the private evidence root containing the enrolled per-original index, the integrated DOI census, the two saved whole-roster library inventories and the stock catalog snapshot. The helper pins the enrolled case index, integrated DOI census, M1 stock catalog and both earlier inventories in its constants. The stock list has 431 records, SHA-256 `3363f9c5c903654f25b5995cda7ccece184c0f15ca5b25e51e7e53edbe92b7d4`. The local catalog and objects must be available for readback. Use a private mode-0700 output directory and a new filename for each invocation.

```sh
python scripts/adhoc/authored_doi_library_20261210.py --root "$EVIDENCE" \
  --library "$LIBRARY" --ordinal 7171022 --out "$OUT/pilot.json"
```

The single-original result had seven DOI keys, 3,734 bytes and SHA-256 `5a86ecf7a8003243fdd1cce6f76f1c479dd2a1413890217f84cff883ebc44052`. It was reopened and checked before running the same command without the ordinal.

```sh
python scripts/adhoc/authored_doi_library_20261210.py --root "$EVIDENCE" \
  --library "$LIBRARY" --out "$OUT/full.json"
```

The complete result had 180,175 bytes and SHA-256 `4326090e64de39c599e286b4f9a1b604e13ac68b1a5f38208994c5c03d6a07db`. Restricting its seven pilot keys to the pilot's citation incidences exactly reproduced their catalog evidence, statuses, source roles and pointers. Both outputs reopened at mode 0600.
