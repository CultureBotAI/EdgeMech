# Missing endpoint labels in the September review population

Of the 16,044,752 eligible September occurrences, **238,356 touch at least one node with a missing label**. These occurrences involve 79,533 distinct nodes. The largest sources are LPSN (124,064 occurrences), BacDive (54,676), PREGO (40,980) and MicrobeDecoder (18,374). The frozen inventory records a category on every affected endpoint. Determining whether the category fits the entity requires the definition and scientific assessment for that node. [Original node inventory and repair ownership](https://github.com/CultureBotAI/EdgeMech/issues/36)

| September population | Occurrences | Affected occurrences | Affected subject roles | Affected object roles | Distinct incomplete nodes |
|---|---:|---:|---:|---:|---:|
| Eligible | 16,044,752 | 238,356 | 34,275 | 205,456 | 79,533 |
| Exact ontology-source match | 1,592,683 | 66 | 37 | 29 | 48 |

Eight incomplete nodes occur in both groups. Their union is the 79,573 nodes in the original triage. A self-loop with gaps at both endpoints contributes one occurrence, one node and two roles. Each count describes the September snapshot. Subsequent repairs require verification against a later graph release. [Earlier release-wide triage](scientific-followups-20261110.md)

## Reproduce the counts

Use the accepted September content inventory, the complete review scope from PR #315 and a private output directory. The reader checks the two pinned manifests, the independent scope receipt, and the bytes of every selected inventory shard and eligibility bitmap. It uses the released row number to join a shard to its bitmap. The result contains aggregate metadata counts and contributes zero scientific or production assessments.

```sh
set -eu
python scripts/adhoc/eligible_endpoint_gaps_20261210.py --inventory "$INVENTORY" \
  --scope "$SCOPE" --partition 0 --output "$OUT/partition0.json"
printf '%s  %s\n' 761cf43b5199b55be7a8f2c4b2bc7bf8eb90b6a48c496a6eb3ba149bdaa7f6c9 \
  "$OUT/partition0.json" | shasum -a 256 -c -
python scripts/adhoc/eligible_endpoint_gaps_20261210.py --inventory "$INVENTORY" \
  --scope "$SCOPE" --output "$OUT/full.json"
printf '%s  %s\n' eb74b01dd3443ef4f2fb1bfb0903db3f631e58d7978fb7559a3765d8dad5ffa6 \
  "$OUT/full.json" | shasum -a 256 -c -
```

The first shard contains 12,145 eligible occurrences and 7,855 exclusions. Its 19 affected occurrences are all exclusions. The private canary SHA-256 is `761cf43b5199b55be7a8f2c4b2bc7bf8eb90b6a48c496a6eb3ba149bdaa7f6c9`. The full report is 1,643 bytes with SHA-256 `eb74b01dd3443ef4f2fb1bfb0903db3f631e58d7978fb7559a3765d8dad5ffa6`.

The second reader recomputes the gap from the label, category and presence fields and tests exact membership of the four released fields against the original ontology tuples. To reproduce it, create DuckDB views named `inventory_parts` and `ontology_keys` over the manifest-listed inventory Parquet files and the frozen tuple Parquet, respectively. Use a clean inventory directory containing exactly the listed shards. The expected tuple-file SHA-256 is `c5fc7f5fd88f85b4fe70fb87c690884125b348b72d084cdb1a5b398fa031ebc0`. Execute [the independent SQL query](../../scripts/adhoc/verify_eligible_endpoint_gaps_20261210.sql) on the same first shard before using the full inventory.

The independent first-shard query returns an explicit zero for each eligible count and 19 excluded occurrences affecting eight nodes. Its two-row CSV has SHA-256 `1e5460a8d228d67b0426dbfb34cd8907548dceec3186f6ace098d1009764e073`. The independent full query reproduced both groups' affected occurrence, subject-role, object-role and distinct-node counts. Its two-row CSV has SHA-256 `c9d1e26986d281d4bca0d3b090005deeb595e675efdf318c1571f180607af251`.
