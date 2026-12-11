# Forty-two outstanding DOI keys in the September activity citation lookup

Of 841,227 eligible BacDive activity originals, 150 have a candidate field parent whose own reference item carries one of the 42 outstanding DOI keys. They cover 24 distinct keys. Twenty-three article keys account for 126 originals and the book key accounts for 24.

| Activity field attribution | Originals |
| --- | ---: |
| One candidate parent carries the DOI | 74 |
| Multiple candidate parents, some carry the DOI | 76 |
| Multiple candidate parents, all carry the DOI | 0 |

The 76 ambiguous originals comprise 31 with multiple explicit entries and 45 with both entry and panel candidates. The saved underlying evidence leaves the historical choice open. Another 1,643 originals have a residual key only in a reference elsewhere in their raw record. The same-record bibliography and record-version categories contribute zero matches for these 42 keys.

The 150 original ordinals are disjoint from the previous 142 field-linked originals in five other families. The union comprises 292 distinct originals and 36 of the 42 DOI keys. Four keys gain their first candidate field link in these six measured families. These counts describe source attribution. Scientific review and article access are separate measures.

## Private replay

Run `scripts/adhoc/intersect_activity_residual_dois_20261211.py --root EVIDENCE --out PRIVATE` and reopen `one.json`. The code checks the enrolled hashes of the source population, the prior key and occurrence tables, and the separately located one-field control. The measured control used a DOI carried by one of two eligible source parents. Its physical release row, producer row and literal raw reference were also checked on M1. The same command with `--full` requires the saved single-field result, reproduces its candidate binding, and checks it again within the population.

The private `full.json` contains 42 per-DOI summaries including zero results, source roles, each matching occurrence identity, raw coordinate and same-item reference pointer. The `record_only` count is per DOI. The overall `record_only_no_field_key` counts distinct original ordinals without any of the 42 keys attached to a field. The qualified prior-versus-current comparison checks the occurrence URN and row digest on any shared ordinal.

| Private artifact | SHA-256 |
| --- | --- |
| Single-field replay | `dc68aad39fbef5b505998158718f8caa4cfb35c676532572e70d550db000aa0a` |
| Full intersection | `6fd066aa68e9bbdc3127cc6fdd9a7e2952c50d9888be79c813b803a5c07ecac0` |
