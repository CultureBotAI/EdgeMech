# Which source documents are available for reviewed originals?

## Library evidence for 191 originals

The December 10 M1 catalog at 15:38 UTC held a verified PDF or other full text for **40 of 294 distinct paper or preprint DOIs** associated with 162 of the 191 reviewed release occurrences. These DOIs came from individual reference or bibliography entries in raw BacDive records. The released identifiers located records for 144 originals. Historical MicrobeDecoder source cells located records for 18 more. The other 29 had no qualifying DOI on either route. [191-original index](https://github.com/CultureBotAI/EdgeMech/pull/723) · [Historical source-cell reconciliation](https://github.com/CultureBotAI/EdgeMech/pull/720)

| Strongest verified local representation per DOI | DOI count |
| --- | ---: |
| PDF | 36 |
| Other full text | 4 |
| Abstract | 14 |
| Bibliographic metadata only | 1 |
| No object identified by the tested catalog and provider formats | 239 |
| Total | 294 |

Of the 294 DOIs, 252 appear only in a record bibliography, 13 only in a reference entry, and 29 in both roles. The historical CSV route contributed 19 distinct DOIs beyond the 275 on the release route. Three of those 19 had an abstract, and the search found no catalog object for the other 16. When counted across overlapping representations, 32 DOIs had an identifiable abstract. The strongest representation per original was a PDF for 121 originals and another full text for 41. A document anywhere in a strain record's bibliography can satisfy that measure. Assessing evidence for a particular edge requires matching the document to its observation and checking the relevant passage.

For example, original 3,278,882 had 84 acquisition DOIs and one verified full text in this catalog check. That text was the paper describing the LPSN database. The two typed references attached to its morphology fields had no matching local article object on the tested routes. The third field reference was a catalogue entry. A per-original full-text count would conceal that gap. [LPSN database paper](https://doi.org/10.1099/ijsem.0.004332)

The offline command below verifies the new index, each enrolled original, the historical CSV report and the pinned 438-record M1 catalog. Each DOI retains its raw pointer, reference or bibliography role, original and route. The first run on original 3,278,882 saved 84 keys with SHA-256 `186ff5a15f94002e3c544adc5c01d9e89f7fd31428468cc937bfc392f73295d6`. Omitting the ordinal saved the complete result with SHA-256 `fbf2ba17897552317d7180ed1381374936441c9b6d9ce6e3c8ea8b88ea3e2523`. This audit reads local sources. Each assessor's documented access, independent findings and formal credit have their own receipts.

```sh
python scripts/adhoc/authored_doi_library_20261210.py --root "$EVIDENCE" \
  --library "$LIBRARY" --cohort 191 --ordinal 3278882 --out "$OUT/pilot-191.json"
```

## Earlier 167-original inventory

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
