# BacDive field citation coverage across nine source families

The September source lookup covers 2,129,957 eligible original edges in nine families. Each physical ordinal and each occurrence ID appears once. Another 2,388,829 of the 4,518,786 eligible primary BacDive originals are outside these maps.

| Field-source evidence | Distinct literal DOI keys | Original edges |
| --- | ---: | ---: |
| Direct field reference or a single reconstructed candidate | 3,320 | 126,984 |
| DOI shared by every retained alternative | 24 | 50 |
| Some alternatives only, with no stronger link at the indicated unit | 4 | 2,021 |
| Any of these | 3,324 | 129,055 |

All 24 DOI keys common to multiple alternatives also have direct or single-candidate support on another original. Consequently the distinct-key rows overlap. The four possible-only keys have no stronger field link anywhere in these nine families. An individual original keeps its local uncertainty when a different original has a stronger link.

The seven [earlier field maps](https://github.com/CultureBotAI/EdgeMech/pull/858) contain 3,317 direct or single-candidate keys and four possible-only keys. All 62,096 [LPSN originals](https://github.com/CultureBotAI/EdgeMech/pull/864) cite the same LPSN database article through their name field, a key already present in the seven. The 99,381 [NCBI TaxID originals](https://github.com/CultureBotAI/EdgeMech/pull/865) add three distinct field keys. Their numeric TaxID fields have zero DOI keys. Their separate classification fields cite 1,449 nonregistry keys across 2,329 originals and the LPSN database key across another 4,112.

The NCBI target-taxon citations contain 2,009 distinct DOI-shaped tokens, including 687 in the literal BacDive roster. On the LPSN targets, 14,466 publication DOI values and 537 list DOI values have separate source roles. Numbered references and bibliography across the NCBI-linked BacDive records contain all 84,671 literal typed DOI keys in the roster. Those records separately carry 99,381 BacDive record-version DOIs. The field-coverage calculation uses the field references alone.

Run `scripts/adhoc/bacdive_nine_family_source_union_20261211.py` with the frozen evidence directory as `--root`, a private `--out` and `--pilot`. Reopen the saved original and verify its classification reference, source item and DOI. For the population run, specify a fresh `--out` and pass that saved file as `--verified-pilot`. The output supplies every input path and SHA-256, the per-key role counts by family, and a separate source-context inventory. These data measure citation provenance. Paper access, reading and scientific review require their own evidence.
