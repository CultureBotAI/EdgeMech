# Eleven BacDive citation-source families

The eleven source lookups cover 2,719,804 of the 4,518,786 eligible primary BacDive originals in the September release. The latest lookup adds 438,289 originals to the previous 2,281,515. All enrolled ordinals and occurrence identifiers are distinct. Another 1,798,982 eligible originals fall outside these families.

| DOI attribution | Added originals | Added family’s distinct keys | Keys already in the same category | Eleven-family distinct keys | Eleven-family originals |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct field or a single reconstructed source | 22,866 | 2,757 | 2,748 | 3,329 | 166,385 |
| Common to every candidate source on an original | 42 | 22 | 3 | 43 | 92 |
| At least one candidate source | 25,564 | 2,840 | 2,828 | 3,336 | 171,169 |

Across all eleven families, seven DOI keys occur exclusively as possible alternatives. All 43 keys common to multiple candidates also have a direct or single-source occurrence elsewhere. Of the 4,692 originals with only possible field DOI evidence, 2,656 belong to the added family. One key previously found only through alternatives now has a single-source occurrence. In the added family 412,725 originals have no candidate field DOI. The report counts whole-record bibliography, reference and version evidence separately.

Exactly 169 originals match all three identity fields in the dated 712-entry review ledger. The added family contributes 11 authored and one historical-only match, bringing the totals to 160 authored and nine historical-only. The citation comparison adds zero assessments.

## Reproduce the private comparison

Use the pinned local source directory and the retained historical BacDive JSON array. The first invocation reopens the two candidate field positions on one ordinary original, checks their original reference identifiers and extracts their DOI/PMID evidence. One reference carries a paper DOI and PMID. The other carries a catalogue URL. Inspect the published control before running the full comparison.

```sh
python scripts/adhoc/bacdive_eleven_family_source_union_20261211.py --root "$EVIDENCE" --raw "$RAW" --pilot --out "$OUT/pilot.json"
python scripts/adhoc/bacdive_eleven_family_source_union_20261211.py --root "$EVIDENCE" --raw "$RAW" --verified-pilot "$OUT/pilot.json" --out "$OUT/full.json"
```

The full invocation replays the ten-family inputs against the earlier per-key counts and census comparison. It checks the saved positive-family control in the full source, including its citation items, and compares the field-source classes against the source owner's independent totals. It also checks each of 9,618 earlier source controls on its physical row digest, panel reference item and DOI set. Prior target, registry and version identifier roles retain their existing definitions. All census matches require literal agreement on ordinal, occurrence identifier and release-row SHA-256.
