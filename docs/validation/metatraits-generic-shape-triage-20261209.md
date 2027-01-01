# MetaTraits cell-shape occurrences for source review

The September 29 release contains 10,601 eligible occurrences with primary source `infores:metatraits`, predicate `biolink:has_phenotype` and object `METPO:1000666` (cell shape). Every one carries the literal `has_percentage` value `0.0`. This count identifies a group for source comparison. Row 649,340 has a documented discrepancy against its retained species summary. Establishing which of the remaining occurrences require correction will take a comparison with their own source distributions. [Individual case](https://github.com/CultureBotAI/EdgeMech/issues/333)

| Selected released rows | Eligible | Generic cell shape | With literal `0.0` |
| --- | ---: | ---: | ---: |
| Pilot, rows 640,001–660,000 | 19,877 | 63 | 63 |
| Entire release | 16,044,752 | 10,601 | 10,601 |

The original TSV and eligibility bitmaps were verified against their SHA-256 digests. The pilot includes the documented issue row. Its aggregate was saved and reopened before the full run. The full aggregate counts each matching release ordinal once. [Replay script](../../scripts/adhoc/count_metatraits_cell_shape_20261209.py) · [Full aggregate](metatraits-generic-shape-counts-20261209.json)

Pilot aggregate SHA-256 `8b24ac384d54879623060d601b009367c984a6f648cffd4ac3b14d47d513c96e`. Full aggregate SHA-256 `e9e951ab5fc217ae0c7991de281d802d9a0e40950b45199c6c1a504f60d849c3`.

A separate SQL count over the original TSV reproduced 63 of 63 zero-valued matches in the pilot and 10,601 of 10,601 in the release. It uses a source-specific eligibility proof and reads the literal percentage as text. Only the plantarum case has an individual retained-summary and primary-paper comparison here. [Independent SQL check](../../scripts/adhoc/verify_metatraits_shape_sql_20261209.py)
