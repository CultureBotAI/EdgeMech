# September review coverage by source and predicate

At the Task94 cutoff on December 11, 2026, **29 of 229 eligible source–predicate combinations have an individually authored ordinary review**. The other 200 combinations contain 8,738,226 eligible originals. Historical decisions or public completion records cover at least one original in 199 of those 200 combinations. A finding about one original applies only to that original.

| Measure | Count |
| --- | ---: |
| Eligible September originals after the frozen ontology exclusions | 16,044,752 |
| Distinct originals with documented or publicly reported review evidence | 720 |
| Authored ordinary reviews | 229 |
| Source–predicate combinations with any review evidence | 228 of 229 |
| Source–predicate combinations with an authored review | 29 of 229 |
| Eligible originals outside the review census | 16,044,032 |

The largest combination without an authored ordinary review is BacDive with predicate `METPO:2000511`. It contains 706,765 eligible originals and one historical decision. GOLD with `biolink:subclass_of` follows with 475,922 eligible originals and one historical decision. MicrobeDecoder with `biolink:has_attribute` has 367,050 eligible originals and one historical decision. The counts can guide case selection within a source. The coordinator still checks each original for prior review and current ownership.

The single combination with zero of the 720 census originals is `infores:metpo` with released predicate `biolink:subclass_of`. The earlier METPO source comparison identified the 1,575 eligible assertions as native `rdf:type` rows. All 297 native `rdfs:subClassOf` rows from the admitted ontology edge file are excluded. The frozen eligibility rule still applies to each physical occurrence.

## Reproduce the measurement

Use the merged September release directory, its frozen selected-scope directory and the verified 720-row census from Task94. Run the reader first with `--pilot`, reopen the result, then pass it back with `--verified-pilot`. Both commands take `--release`, `--scope`, `--census` and a fresh `--out` path. [Measurement script](../../scripts/adhoc/review_source_predicate_coverage_20261211.py)

The first physical shard contained 20,000 rows, of which 12,145 were eligible and 101 had census evidence. The full run reproduced all pilot groups, checked all 882 eligibility bitmaps, authenticated the merged member, and matched all 720 reviewed identities by ordinal, occurrence ID, raw row digest and source. It reconciled each source's eligible, historical, authored and reported-only counts to the Task94 ledger. The saved pilot SHA-256 is `e2ffdd900ce34d62ca2e8d2c636eb4a58615ffc33daa953459c6e046b8361388`. The full report SHA-256 is `2412f59af5e251f815cb6798ca0792ebcd842f6227f686d5507f7941993bdb72`. This measurement adds zero assessments.
