# Direct DOI leads for the September BacDive cell-shape cohort

Of 15,576 eligible release occurrences, 7,111 have at least one typed bibliographic DOI on a reference linked to the matching cell-shape field. For 7,107 occurrences every linked literal DOI has an exact source identification in MED or Crossref. The remaining four have a registry miss and a separate publication identification tied to the particular raw reference item. [Field inventory](https://github.com/CultureBotAI/EdgeMech/pull/345) · [Occurrence–DOI pairs](https://github.com/CultureBotAI/EdgeMech/pull/359) · [Literal DOI identifications](https://github.com/CultureBotAI/EdgeMech/pull/688)

| Source status, counted once per release occurrence | Occurrences |
| --- | ---: |
| All direct DOI keys have a matching indexed DOI for a PMID in the frozen roster | 6,980 |
| All direct DOI keys have an exact Crossref registration | 126 |
| One MED-concordant key and one Crossref-registered key | 1 |
| Literal missed both registries, external identity matched the raw reference item | 4 |
| Matching shape field with no qualifying direct DOI | 8,454 |
| No exact matching shape field in the raw record | 11 |
| **Total** | **15,576** |

The 7,179 raw field–reference paths reduce to 7,164 distinct occurrence–DOI pairs and 2,919 distinct literal DOI keys. Of the original occurrences, 7,058 have one key and 53 have two. An occurrence with two keys appears once in the table above. The 8,465 occurrences with no direct key can still have record-level bibliography or other sources.

| Identifier outcome | Occurrence–DOI pairs | Distinct literal DOIs |
| --- | ---: | ---: |
| MED-concordant | 7,033 | 2,843 |
| Exact Crossref registration in the residual roster | 127 | 73 |
| Item-specific external identification | 4 | 3 |

All 2,919 literal keys were present in the full report. None fell among its unresolved or discordant MED entries, or its scheme-classified StrainInfo keys. MED concordance comes from a same-item DOI–PMID pair somewhere in the frozen roster. The joined ordinal may use another raw reference item carrying the same DOI. For the four external identifications, the join also checked BacDive record ID, DOI pointer and both raw reference IDs. An externally indexed DOI stays attached to those paths. [DOI roster](https://github.com/CultureBotAI/EdgeMech/pull/522) · [Citation identity checks](https://github.com/CultureBotAI/EdgeMech/pull/531) · [Separate MED exception audit](https://github.com/CultureBotAI/EdgeMech/pull/695)

The compilation DOI `10.1128/msphere.00237-17` occurs on 3,702 originals, including 48 that also have another direct DOI. Among the five two-DOI originals without that compilation, ordinal 3278882 is the sole mixed-status occurrence. Its two morphology observation owners point to different BacDive reference items (22938 and 22939). An independent ownership check found this ordinal outside the 164 authored originals, the historical 488 and the frozen ten. It is a candidate for comparing the two field attributions after a check of current reservations and earlier source reads. The four external-identity occurrences include 3225222 and 3296293, both already examined in prior source work. [Coverage cutoff](https://github.com/CultureBotAI/EdgeMech/pull/673) · [Prior source investigation](https://github.com/CultureBotAI/EdgeMech/pull/368)

This census measures identifier coverage. Whether the paper describes the relevant strain, supports this field, or supplied the historical transformation requires separate evidence. The join read only three pinned metadata files. Scientific assessments, calibration credit and production credit added here are all zero.

## Reproduce the join

Run the helper from a checkout with EdgeMech's development dependencies. Pass the full #345 occurrence stream, the full #359 pair stream and the full #688 gzip. The script checks each digest before use. Use a private output directory and fresh filenames.

```sh
python scripts/adhoc/bacdive_shape_doi_identification_20261210.py \
  --occurrences "$SHAPE_OCCURRENCES" --pairs "$FIELD_DOI_PAIRS" --census "$DOI_CENSUS" \
  --ordinal 3225222 --output "$PRIVATE/canary.json.gz"
gzip -dc "$PRIVATE/canary.json.gz" | jq '.rows[0].links'
```

For 3225222, the saved result binds raw DOI `10.1099/ijs.0.02064-0` to its reference pointer and separately records indexed DOI `10.1099/00207713-52-5-1551`. After checking that record, omit `--ordinal` and choose a fresh output path for all 15,576. Reopen the gzip and inspect `.summary` for exclusive occurrence counts, overlapping status counts and pair/key denominators.

| Stored result | Bytes | SHA-256 |
| --- | ---: | --- |
| One occurrence | 740 | `69585f458826e6e9bb9bc75d07fae35a990fcc52bb7480b95476b2649dcfe811` |
| Full cohort | 1,353,042 | `b87d965b5944754eaab275bd1543499dfe7ffa0158200156f8b07af2d0002a0c` |
