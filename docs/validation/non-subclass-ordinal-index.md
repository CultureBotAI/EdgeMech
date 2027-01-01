# September release review coverage by ordinal

The download contains one byte for each original physical row after the header. The byte at offset `ordinal - 1` identifies scope and documented review coverage at a particular census cutoff. A user can locate the remaining originals without comparing millions of text rows with three overlapping ledgers.

| Bit value | Meaning when set |
| ---: | --- |
| 1 | Eligible under the frozen four-field ontology exclusion |
| 2 | Eligible and the physical predicate is other than `biolink:subclass_of` |
| 4 / 8 | Documented / authored in the combined M1 and M5 census |
| 16 / 32 | Documented / authored in the public M5 cohort |
| 64 / 128 | Documented / authored in the operator-registered M5 cohort |

Review bits apply only to the requested non-subclass population. With bit 2 set and bit 4 clear, an original lies outside the documented combined census. With bit 2 set and bit 8 clear, it lacks an authored review in that census. Historical decisions and public status reports can set a documented bit without setting the authored bit. A lookup measures historical coverage. Live reservations, article reading, scientific outcomes and production admission each need their own evidence.

## Generate and read the archive

Run `scripts/adhoc/index_non_subclass_review_coverage.py` in the repository's Python environment. Supply `--edges` with the original named release member, `--scope` with the eligibility manifest beside its shards, `--cohort` with the sealed cohort database, and `--out` with a new ZIP path. Supply the independent pins for the two operands using `--scope-sha256` and `--cohort-sha256`. The full release hash comes from the scope manifest. The reader verifies every shard, the complete release member and each enrolled original's occurrence identity, physical row hash, predicate and primary source. Use `--ordinal` to exercise the same checks on a single output byte before generating the full file.

Extract `status.bin`, `groups.tsv` and `manifest.json` from the ZIP. For a single-ordinal archive, the byte at offset zero corresponds to the manifest's `first_ordinal`. In a full archive, the following command reads original 3442694.

```sh
od -An -tu1 -j 3442693 -N1 status.bin
```

The output at the 1,114-original cutoff is 15 (bits 1, 2, 4 and 8). At 1,113 it was 3. This was the only byte that changed between the two cuts. `groups.tsv` lists eligible, documented, authored and remaining counts for each source/predicate group and each cohort. The group counts retain every physical duplicate as a separate occurrence.
