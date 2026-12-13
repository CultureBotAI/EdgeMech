# September BacDive field citations across both oxygen reference routes

At the 1,102-original census cutoff, 399 additional eligible non-subclass originals cite the same DOI through every matching oxygen field or keyword and every numbered reference on those paths. This supplements the existing seven field maps and the catalogue-field supplement. All 197 DOI keys already had a field citation elsewhere in the release. The September source does not record which input won de-duplication on edges with multiple candidate fields.

| Citation coverage at this cutoff | Original–DOI pairs in the release | Pairs on documented originals | Distinct DOI keys on documented originals |
| --- | ---: | ---: | ---: |
| Both methods, mixed M1 and M5 census | 273,962 | 300 | 169 |
| Both methods, M5 public census | 273,962 | 164 | 62 |
| Both methods, M5 registered census | 273,962 | 152 | 52 |

The release-wide union spans 3,387 DOI keys. It contains 273,563 pairs from the frozen field maps and 399 pairs from oxygen reference agreement. The mixed census contains 299 frozen pairs and one oxygen addition. The existing strict review ledger also includes other documented source routes and has its own denominator. An occurrence can have multiple citations when its full BacDive record is the unit of attribution.

At 1,103 originals, the accepted review for 5950845 adds one mixed frozen pair on the previously represented Long and Gu article. The mixed total becomes 301 pairs on 169 keys. Of the 399 oxygen pairs, 398 remain outside the mixed census and all 399 remain outside the M5 public census.

The report joins independently reconstructed reference agreements to the original oxygen audit by ordinal and physical row hash. It checks that each selected original is absent from the two frozen sources and counts the oxygen contribution separately for each cohort. It emits every work in the selected inventory, including keys with zero evidence under both methods. Reading a cited paper or verifying a phenotype is a separate case-level finding.

To reproduce with the private evidence root, run:

```sh
reader=scripts/adhoc/compare_oxygen_field_coverage_20261213.py
python "$reader" --evidence "$B" --cutoff 1102 --roster publisher-inclusive --doi 10.1099/ijsem.0.002429 > pilot.tsv
```

Inspect the saved row for the Chen paper. It has 51 frozen pairs and one supplemental oxygen pair, with two frozen and one supplemental pair in the mixed census. Both M5 cohorts have two frozen pairs for this DOI. After verifying the pilot, omit `--doi` to emit the full table. Select `--roster registered` for the 85,175-key inventory or `--roster publisher-inclusive` for all 85,186 keys.

For the 1,103 successor, use `--cutoff 1103` and pilot the added original's DOI, `10.1099/ijsem.0.003474`, before exporting each full inventory.
