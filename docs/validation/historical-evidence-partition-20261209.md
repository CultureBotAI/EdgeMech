# Search the September release by evidence of an earlier assessment

The frozen September release contains 17,637,435 edge occurrences. The selected scope contains 16,044,752. Three dated withholding bundles and the ten-case quotation pilot establish an individual pre-restart assessment for at least 475 eligible occurrences at the cutoff of 2026-11-20 05:26:45 UTC. The private index combines those source identities with the eligibility bits for every release ordinal. Each ordinal has one status. [Release scope](https://github.com/CultureBotAI/EdgeMech/pull/315) · [Four-source attestation](https://github.com/CultureBotAI/EdgeMech/pull/382)

| Status | Occurrences | Operational use |
| --- | ---: | --- |
| Eligible with verified pre-cutoff assessment | 475 | Preserves the original occurrence ID, physical row hash and source groups for a later re-review. |
| Eligible without such evidence in these inventories | 16,044,277 | Search this set first and check current reservations and completions before assignment. Other historical archives can still have evidence for a member. |
| Excluded by the selected ontology rule | 1,592,683 | Preserves scope exclusions, including 125 of the 600 historical witnesses. |

This accounts for every ordinal against four frozen inventories. Historical artifacts beyond these inventories still have incomplete date, identity or release linkage. In particular the November 100-case transform assessments lack a proven transfer to the September physical release rows. The native campaign owner retains authority for formal Queues A and B. Later work cannot convert a search result into a pre-cutoff assessment. The index adds zero scientific review credit. [Historical transform evidence](https://github.com/CultureBotAI/EdgeMech/pull/403) · [Campaign partition requirements](https://github.com/CultureBotAI/EdgeMech/issues/224)

## Operational lookup

The standalone reader and the 291,641-byte private gzip are sufficient for lookup on M5. The reader uses Python 3’s standard library. It accepts one-based release ordinals and authenticates the capsule before reading it. For search, `--after` is exclusive and `--limit` is bounded at 1,000. The optional `--skip-file` accepts current reservations and completions as one ordinal per line. The output records the skip-file digest. It does not update the frozen membership.

```sh
reader=scripts/adhoc/read_historical_evidence_partition_20261209.py
index="$EVIDENCE/evidence-status-partition-224/full.json.gz"
pin=36d2b549ff4aec09e9a86f3e0a9b27bc2bab4629c5eb53e31c0b00462171e027
python3 -I -B "$reader" lookup --index "$index" --index-sha256 "$pin" --ordinal 3442723
python3 -I -B "$reader" search --index "$index" --index-sha256 "$pin" --after 7491 --limit 3
```

The persisted point checks returned a pre-cutoff wave witness for ordinal 7,492 and no historical witness in these four inventories for eligible ordinal 3,442,723. The range search above returned ordinals 7,504, 7,505 and 7,526. With 7,504 on an example skip list the first two results were 7,505 and 7,526. A null witness requires checking current assignments and other archives before calling that occurrence unreviewed.

## Reproduction

Both the writer and independent verifier use the original scope manifest (`cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8`) and the full historical attestation (`261f06ef982376c50c948b5351f3ce865dc39c359a27ce854487656e48eedbd9`). The verifier reconstructs disjoint ordinal sets from each original eligibility bitmap, recreates the historical occurrence IDs from physical row hashes, and checks their union against all 882 partition ranges. The full graph is not needed. The private index preserves the original compressed bits; it adds the sparse historical witnesses and per-partition counts.

```sh
build=scripts/adhoc/index_historical_review_evidence_20261209.py
check=scripts/adhoc/verify_historical_evidence_partition_20261209.py
scope="$EVIDENCE/selected-review-scope-v1"
history="$EVIDENCE/historical-source-time-224/full.json"
out="$EVIDENCE/evidence-status-partition-224"
python "$build" build --phase canary --scope "$scope" --history "$history" --output "$out/partition0.json.gz"
python "$check" --phase canary --scope "$scope" --history "$history" --index "$out/partition0.json.gz" --output "$out/partition0-readback.json"
```

Partition zero returned 90 eligible historical witnesses, 12,055 other eligible ordinals and 7,855 exclusions. Its index SHA-256 was `a102589faae1491947db1cf413aaf5a0b563cbf767716b4eca57bb7e038c8d5a`, with readback `577afe5c479250a5eff9424849b22a97032e1a82d225251af9e9742f0a5442f6`. After reopening that result, run the same commands with `--phase full` using `full.json.gz` and `full-readback.json`. Full readback SHA-256 was `5b363755dda06a013664e1f4c0e959b1da6ebb228613dc9ec705c7b107de0a57`. The standalone reader SHA-256 was `309c61d03b7857485abf92ade37fb6465d7cbd4ef2704fc83d057b0b8c16fc27`.
