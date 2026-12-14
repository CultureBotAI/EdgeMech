# BacDive record and field citations on non-subclass originals

The September release contains 14,036,783 eligible non-subclass originals. At the 1,117-original review cutoff, 1,028 of these originals had a documented review and 556 had an authored review. The table below counts **original–article pairs**. An original can appear with several articles, and an article can appear with several originals.

| Cohort | Cited on the linked BacDive record | Qualified field citation | Both | Record only | Field only |
|---|---:|---:|---:|---:|---:|
| All eligible non-subclass originals | 16,864,380 | 281,364 | 279,380 | 16,585,000 | 1,984 |
| Combined documented reviews | 3,760 | 311 | 306 | 3,454 | 5 |
| Public M5 documented reviews | 2,460 | 164 | 162 | 2,298 | 2 |
| Registered M5 documented reviews | 2,352 | 152 | 150 | 2,202 | 2 |

A record citation means the release original has an explicit BacDive record locator and that record contains an assigned citation to the work. The direct-field comparison uses the physically reconciled source or compiler positions, including the later descriptive halophily comparison. The 1,984 field-only pairs all lack an explicit BacDive locator on the original. Among the 279,380 pairs with both forms of evidence, 88,267 have the work only in the record’s numbered references and 191,113 have it in both the numbered references and bibliography. No pair in this intersection depends solely on a record bibliography entry. These counts describe source correspondence. Paper reading and scientific acceptance have separate records.

The download preserves all 85,186 literal DOI keys, including five with zero qualifying record context. The indexed view contains 85,183 articles after applying the documented aliases. Counting each literal separately gives 16,865,009 eligible original–DOI pairs with record context. Counting by article gives 629 fewer pairs. The rows for public M5, registered M5 and the combined cohort overlap.

## Reproduction

Use the immutable evidence paths and hashes in `scripts/adhoc/measure_native_record_field_overlap.py`. The DOI pilot is the article linked by the structured source field on original 3385123. Across all eligible release originals this work has 25 record-context links and 11 qualifying field links, all 11 within the 25.

```sh
python scripts/adhoc/measure_native_record_field_overlap.py --evidence "$EVIDENCE" --out "$RESULT/pilot" --indexed-work 10.1099/ijsem.0.002803
python scripts/adhoc/measure_native_record_field_overlap.py --evidence "$EVIDENCE" --out "$RESULT/full"
```

`by-work.tsv.gz` gives the three mutually exclusive native roles (numbered only, bibliography only and both), their field intersections, and the record-only and field-only counts for each work and cohort. `summary.json` includes the input digests and the locator checks on the field-only pairs. The complete run reconciles every literal key’s field counts in all four populations against the separately verified 285-column citation table. The native index retains the 1,166 unresolved bibliography positions for which an article DOI has yet to be assigned.
