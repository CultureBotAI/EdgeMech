# Numbered citations for the two BacDive aerotolerance terms

The September mapping gives two separate endpoints for `aerotolerant` (METPO:1000609) and `microaerotolerant` (METPO:1000610). The 21 and five released originals respectively all passed the signed eligibility check. For each original, every shared column matches a single BacDive supplier row and the strain identifier matches a single archived raw record. Every matching General tag has an array position.

| Native literal | All-reference DOI agreements | DOI on some references | No typed DOI | Eligible originals |
|---|---:|---:|---:|---:|
| aerotolerant | 6 | 3 | 12 | 21 |
| microaerotolerant | 2 | 2 | 1 | 5 |

Seven of the eight all-reference agreements come from structured fields alone. One cites the same numbered DOI on both the structured field and the matching General tag. Section-level references are used for General tags. A record can have a DOI on its structured observation and a catalogue reference on its matching General tag. That combination is retained as partial. No native record in either population has multiple competing typed DOIs. The released phenotype edge by itself cannot identify which of two possible source positions the compiler used.

The eight agreements are eight distinct physical-original–literal-DOI pairs on eight keys already in the 1,114 signed field coverage. None of the pairs intersects any earlier signed layer, the five separately tracked Li candidates or the three reviewed cohorts. The cumulative eligible union reaches 280,364 signed pairs on 3,387 literal keys (3,386 indexed works), or 280,366 pairs with the two remaining Li candidates. Mixed reviewed coverage stays at 311 pairs on 172 keys, public M5 at 164 on 62 and registered M5 at 152 on 52. A source-link count gives no individual assessment or literature-reading credit.

Use the [oxygen source reader and jq classifier](bacdive-aerobe-numbered-citation-coverage.md) with each endpoint, running `--pilot` before the whole cohort. Use the same endpoint with `compare_bacdive_aerobe_pairs_1111_20261213.py` and save its full pair tables under `aerotolerant/full-overlap/` and `microaerotolerant/full-overlap/`. Run `append_aerotolerance_citations_1114.py` with `--evidence`, `--pair-dir`, `--roster`, and `--out`. The export pilot uses `--pilot` and one soil-isolate article with a common numbered reference. The complete 217-column outputs have 85,175 and 85,186 DOI keys. Projecting columns 1–161 restores each prior full table and recompressing with `gzip -nc` restores its prior gzip bytes.
