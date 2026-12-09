# BacDive citation ownership for 120 September assembly edges

The original graph row, native MicrobeDecoder record, frozen GTDB assembly row and BacDive strain record identify the same collection deposit on **120** additional eligible September occurrences. Their raw citations increase the number of eligible occurrences with a known citation route from **4,571,673 to 4,571,793 of 16,044,752**. Each of these occurrences has a unique versioned assembly match and an explicit, unique BacDive source record. The 120 records contain 259 bibliography DOI mentions, 396 reference DOI mentions and 120 record-version DOI mentions. The first two fields contain 349 distinct normalized DOI keys. [Parent source inventory](https://github.com/CultureBotAI/EdgeMech/pull/454) · [Independent GTDB comparison](https://github.com/CultureBotAI/EdgeMech/pull/455)

| Measurement | Before | After |
| --- | ---: | ---: |
| Assembly occurrences examined for this accounting | 14,063 | 14,183 |
| Assembly occurrences with typed citations | 14,062 | 14,182 |
| Distinct assigned BacDive records | 14,057 | 14,177 |
| Distinct typed reference or bibliography DOI keys | 34,245 | 34,490 |
| Recognized StrainInfo dataset DOI keys within that total | 9,911 | 10,018 |
| Eligible occurrences still without a verified citation route | 11,473,079 | 11,472,959 |

The earlier independent routes cover 4,557,611 occurrences. The reader authenticates each September row, excludes prior raw locators and graph publications, verifies both endpoints to rule out strain-accession overlap, then recomputes the union from v4, the two previously verified occurrences and the 120 additions. The canary occupies one of the 120. All raw DOI witnesses remain searchable by their original JSON pointer, literal, role and span. A record-version DOI identifies the BacDive record itself. An external primary paper belongs to a separate evidence record. [Earlier two cases](https://github.com/CultureBotAI/EdgeMech/pull/446)

Of the 120, 103 have a direct synonym-to-correct-name link in GSS and 11 have the same GSS ID. Four separately examined links identify a nominotypical subspecies as a synonym of its species, at original ordinals 7,685,422, 7,756,230, 7,875,802 and 16,869,005. Two other links document spelling corrections, at 7,709,772 and 7,890,097. For each of those six, the original GSS taxon points directly to the released name, both list the identical type deposits, and the literal three-source deposit belongs to that type list. The private six-case readback has SHA-256 `34321250a63b2a7fc21cb0db4fc6b3a7f7620d0f5c75772bad9a9c8a0927906b`.

The remaining 65 of the 185 original source discrepancies comprise 53 with a shared strain designation, two with partially matching strain identifiers and ten without a native BacDive ID. These can be examined individually. This accounting adds zero scientific judgments, calibration cases or production admissions.

## Reproduction

Use the frozen September census, selected ontology exclusions, verified local BacDive catalogue, and private readbacks from the cited comparisons. The reader authenticates each input before use. Run a single canary and reopen the nonempty output before repeating the command for the full phase.

```sh
PYTHONPATH=src "$EDGE_PYTHON" scripts/adhoc/assign_verified_assembly_deposit_citations_20261209.py \
  --phase canary --out "$PRIVATE/canary.json" \
  --residual "$SOURCE_INVENTORY/full-v2.json" --gtdb "$GTDB_COMPARISON/full.json" \
  --six "$GSS_CHECK/individual-decisions.json" \
  --base "$V4/full-v4.json.gz" --base-readback "$V4/full-readback-v4.json" \
  --supplement "$EARLIER_TWO/citation-full-v3.json" --census "$CENSUS" --scope "$SCOPE" \
  --catalog "$CATALOG" --verifier-receipt "$CATALOG_READBACK"
```

The canary bound ordinal 7,682,713 to BacDive 13019, native source row 15,348 and JCM 13306. Its output SHA-256 was `2bfe4c6a06f004023fec38699c34cc7922777e7946bad41c6e08e771ee77c5d0`. Using `--phase full` and a separate output, the 487,885-byte private readback had SHA-256 `eb0b70da377953f171e019ac9b34b20bd3194b518d60180ea2585cf7c038011b`.
