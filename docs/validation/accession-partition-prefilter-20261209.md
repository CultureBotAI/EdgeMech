# Release partitions that need a collection-accession lookup

The frozen accession matcher finds candidates in **254 of 882 partitions**. M5 can skip the other **628** when running this specific lookup. A smaller first pass across **48 partitions** reaches all **197,540 eligible occurrences** that have a supported accession spelling and no explicit BacDive locator. Source-record matches and DOI candidates require a separate lookup. [Frozen matcher and partition-150 lookup](https://github.com/CultureBotAI/EdgeMech/pull/383)

| Eligible endpoint and locator status | Occurrences |
|---|---:|
| Supported accession, no explicit locator | 197,540 |
| Supported accession, explicit locator also present | 128,531 |
| Unsupported strain spelling only | 56,370 |
| Neither a supported accession nor an unsupported strain spelling | 15,662,311 |
| **All eligible** | **16,044,752** |

All 17,637,435 release occurrences were scanned. The selected scope excludes 1,592,683. Among eligible occurrences, 326,071 had a supported endpoint and zero had both a supported and an unsupported strain spelling. A total of 4,385,823 eligible rows carried an explicit BacDive locator somewhere in their subject, object or publications. Each row counts once regardless of endpoint repetition or the number of locators.

| Partition group | Count | Inclusive partition numbers |
|---|---:|---|
| At least one supported row without an explicit locator | 48 | 145–152, 384–416, 839–845 |
| All supported rows already carry an explicit locator | 206 | 153–358 |
| Zero supported eligible rows | 628 | 0–144, 359–383, 417–838, 846–881 |

Partition 150 has an existing full lookup and readback. Among the other 47 partitions in the first group, partition 149 has the most supported rows without an explicit locator (18,658), followed by partition 146 (18,218). Confirm current worker assignments before scheduling. A locator can belong to a different endpoint or to a publication field. The 206 partitions in the second group can still add accession-specific provenance to those rows.

## Verification

The prefilter reads the original row bytes and the ordinal-aligned eligibility bitmap from each authenticated census partition. It uses the subject/object grammar from `endpoints()` and the release locator parser from the retained lookup, pinned to the source used by PR 383. An endpoint with the direct BacDive strain-ID spelling bypasses the unsupported-accession category. The procedure uses no external services or citation catalog and adds zero scientific or production reviews.

Run `scripts/adhoc/prefilter_release_accession_partitions_20261209.py` with `--census`, `--scope`, `--output` and `--phase canary` for partition 150. Run `scripts/adhoc/verify_accession_prefilter_canary_20261209.py` against the saved prefilter result and the prior factored lookup readback. An independent DuckDB check of the same source partition reproduced 20,000 eligible, 19,639 supported, 361 unsupported-only and zero mixed or uncategorized occurrences. The prior lookup independently recorded zero explicit locators. The pilot and verifier SHA-256 values were `2f3c6545f854a44fb2ef00d15ee0db9028948370689a1ca2ea1573d0df365e92` and `5a76e32de5138d634c43079d03ed3a98352fe3591f4ff99893f4433c23495855`.

The same prefilter with `--phase full` wrote a private 558,875-byte JSON file holding the counts and input hashes for all 882 partitions. Its SHA-256 was `92506a7bfcd08032a23d6d663f14aaf847bc8f5354a627dc5b08e449344c6c2d`. Readback confirmed that its partition-150 record matches the saved pilot and its disjoint partition lists cover indices 0 through 881. The release-manifest SHA-256 is `f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2` and the selected-scope SHA-256 is `cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8`.
