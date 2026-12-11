# Ten BacDive citation-source families

The September release contains 4,518,786 eligible originals with primary source BacDive. The first nine source maps enroll 2,129,957. The tenth map follows accession-subject assignments to the historical NCBI taxonomy and adds 151,558 primary BacDive originals. Another 58 assignments belong to a different primary producer.

Run the local reader from the repository checkout with the private dated source root. The first invocation writes a private one-original control. Inspect its release ordinal, occurrence identifier, row hash, collection field, named reference item and source roles. The second invocation checks its saved bytes before opening either population.

```sh
python scripts/adhoc/bacdive_ten_family_source_union_20261211.py --root "$EVIDENCE" --pilot --out "$OUT/pilot.json"
python scripts/adhoc/bacdive_ten_family_source_union_20261211.py --root "$EVIDENCE" --verified-pilot "$OUT/pilot.json" --out "$OUT/full.json"
```

The cumulative report verifies every prior per-key family count and compares incoming physical ordinals and occurrence identifiers across all ten families. Its 712-entry historical census join requires agreement on the ordinal, occurrence identifier and released row hash. Each match retains the census evidence category.

For the collection family the direct column includes uniquely bound deposit, name and numeric field DOI keys, including separately labeled registry references. The wider candidate column also includes DOI keys available through competing or unresolved deposit-field alternatives. The per-role table gives separate counts for rank-fallback papers and rank-fallback registry references. Literal identifiers appearing in an NCBI target citation, an entire BacDive record or a record-version link have their own source counts. This comparison measures identifier provenance and adds zero scientific assessments.

The replay found 2,281,515 distinct ordinals and 2,281,515 distinct occurrence identifiers. Another 2,237,271 eligible primary BacDive originals fall outside these ten source families.

| Field attribution in the ten families | Distinct literal DOI keys | Originals |
| --- | ---: | ---: |
| Direct reference or a single reconstructed candidate | 3,320 | 143,519 |
| Shared by all retained alternatives | 24 | 50 |
| Possible only, with no stronger link for that key or original | 4 | 2,036 |
| Any candidate | 3,324 | 145,605 |

All 24 keys common to multiple candidates appear as direct keys on other originals. The collection family adds 16,535 direct originals and 15 possible-only originals. All its DOI keys already occur among the first nine families. The historical rank lookup adds zero keys and zero previously uncovered originals to either the direct or wider population totals.

Exactly 157 originals match the 712-entry review census on all three physical identity fields. They include 149 individually authored reviews and eight historical-only records. Two of the historical-only records belong to the new collection family. Zero matched records are in the reported-only category.
