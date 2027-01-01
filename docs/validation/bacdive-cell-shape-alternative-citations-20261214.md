# BacDive cell-shape citation alternatives

The September cell-shape field inventory contains 15,576 eligible physical originals. It preserves 7,179 numbered publication paths, or 7,164 distinct original–literal DOI pairs. Multiple observations or numbered sources can describe the same released shape.

| Structured shape DOI keys per original | Keys retained in the 1,134 physical lookup | Originals |
|---:|---:|---:|
| 0 | 0 | 8,465 |
| 1 | 0 | 1,583 |
| 1 | 1 | 5,475 |
| 2 | 0 | 53 |

All 106 alternatives on the 53 two-work originals have a source-field owner. The seven-family map labels each of these pairs as supported by **some matching fields**. The 1,583 omitted pairs on single-work originals have the same qualification. The 5,475 pairs admitted by the lookup consist of 5,466 pairs on a sole matching field and nine on all matching fields. No shape original has an additional lookup-only pair in this comparison.

The second reader follows the enclosing General reference for an exact bare shape keyword in a list. It retains each numbered ID, item pointer, typed raw spelling and normalized DOI separately from the structured cell morphology observations. A scalar or a spelling that matches only after normalization is reported as a candidate and contributes zero to the exact-keyword counts. All 14,449 matching tag positions on this release are literal list members.

| Exact source routes | One common key | One key on some alternatives | Multiple keys | No typed key | Originals |
|---|---:|---:|---:|---:|---:|
| Structured shape and General keyword | 2,075 | 4,651 | 81 | 7,631 | 14,438 |
| Structured shape only | 296 | 18 | 2 | 811 | 1,127 |
| General keyword only | 4 | 0 | 0 | 7 | 11 |

A common key occurs on every relevant numbered reference for the exact source routes. The 2,375 single common-key originals represent 1,500 distinct literal keys. The four General-only cases share one compilation DOI. Their citation is inherited from General. These comparisons describe a retained raw snapshot. The release lacks the source pointer for the surviving graph row, and its exact historical raw input has not been certified. Neither comparison assigns an individual paper reading.

## Reproduction

For the structured-pair comparison, pass the archived `full-700.json.gz` from the shape DOI identification audit and the signed 1,134 physical lookup, SHA-256 `67250024e3397497ff22654f418f218eebc905378836e20cbbcd2b63a539568b`. The reader checks the signed file, cutoff, full release span and field-pair count on both single-ordinal and whole-population runs. For the route comparison, pass the pinned `occurrences.jsonl` from the cell-shape field inventory, the retained raw DOI catalogue and the source repository containing the dated mapping and frozen data. Both readers accept `--ordinal` to exercise an individual selection. The pilot was 6607755, with one DOI on the structured field and a separately numbered catalogue source on the General keyword. With that option omitted, the programs reopen the whole population. Each writes to a new output path. Aggregate counts are printed to standard output.

~~~sh
python scripts/adhoc/compare_shape_physical_doi_pairs.py \
  --source "$SHAPE_IDENTITIES" --database "$PHYSICAL_LOOKUP" \
  --database-sha256 "$PHYSICAL_SHA256" --output "$OUT/field-pairs.tsv"
python scripts/adhoc/compare_shape_reference_routes.py \
  --kg "$SOURCE_REPO" --catalog "$DOI_CATALOG" \
  --occurrences "$FIELD_OCCURRENCES" --output "$OUT/source-routes.jsonl"
~~~

The first table carries DOI identity status and exact physical row identity. In the route JSONL, the source DOI spelling, pointer, offsets and owning reference are in the individual `doi_occurrences` entries. Bibliography attached to a record takes no role in the all-source agreement test unless it belongs to the specific numbered reference. Retain the original spelling when comparing with a differently dated registration or indexed-work reconciliation.

To check the source of the omitted pairs, import the first TSV into SQLite as `field_pairs` using tab mode and attach the frozen seven-family database as `seven`. The left join retains unmatched rows. On this release the result has four groups and none have a missing qualification.

~~~sql
SELECT a.structured_doi_count, a.lookup_present, s.qualification, s.sole_or_all, count(*)
FROM field_pairs a
LEFT JOIN seven.lookup s ON s.ordinal = CAST(a.ordinal AS INTEGER)
  AND s.occurrence_id = a.occurrence_id AND s.row_sha256 = a.row_sha256
  AND s.doi = a.literal_doi
GROUP BY 1,2,3,4 ORDER BY 1,2,3,4;
~~~
