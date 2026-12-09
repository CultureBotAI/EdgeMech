# Raw collection-field matches for the remaining strain endpoint spellings

The frozen endpoint check left 56,370 eligible occurrences outside the simple collection-and-integer accession grammar. These occurrences are disjoint from the 326,071 measured in [PR 388](https://github.com/CultureBotAI/EdgeMech/pull/388). Replaying the graph producer’s spelling against the original collection field locates raw source material for 49,915 of the 56,370. The unit here is a release occurrence. The 255 affected partitions contain 24,051 distinct endpoint spellings, and 23,464 occurrences already have an explicit BacDive locator. Each saved row retains its release ordinal, source hash, endpoint roles and raw alternatives.

| Original source match | Eligible occurrences |
| --- | ---: |
| One raw record, one distinct literal spelling | 49,698 |
| More than one literal spelling in the same raw record | 13 |
| Multiple raw records | 204 |
| No matching raw collection field | 6,455 |

For example, the literal `IFO 3283-01` generated the release endpoint on ordinal 3,001,385. The previously supported grammar accepts one collection prefix and one positive integer. Some remaining values are qualified accessions, aliases or free text. Recovering the raw spelling supplies a source locator. Verifying collection identity, citation ownership and the paper’s claim requires a separate check. This inventory awards zero new bibliography or scientific coverage.

The producer reads the frozen #385 prefilter, census, scope bitmap and retained BacDive index. Its independent verifier reopens each selected original release row, confirms membership against the per-partition totals, and reconstructs the literals and character positions from the original 99,392-record BacDive JSON array. The single partition-150 run wrote 361 rows. Of these, 359 matched one spelling in one record, one matched two spellings in a single record, and one matched multiple records. That source readback preceded the full run.

| Verified private output | SHA-256 |
| --- | --- |
| Partition-150 artifact | `1dea03c0a6ee84346d2ed609c366822aed94c91aee21e91b46012b5a866a60e9` |
| Partition-150 readback | `b61e4ea20bd411a595dce8ed1f8607a9649fd9295fdb70eb06a5f239ae062c76` |
| Full artifact | `2b2ea14ebeeca5b8216aef791d3d5c1556689fbd615437687810c83a3ec1a128` |
| Full readback | `57639de263c7aa88ee5642d94b87a53516a69e9bc079769d817daa649e2fa913` |

Use the same Python environment for both commands. Supply the original corpus and its authenticated inputs described in [the release prefilter](accession-partition-prefilter-20261209.md). Run phase `canary` before `full` and retain each result at a separate private output path.

```sh
python scripts/adhoc/locate_unsupported_strain_sources_20261209.py --census "$census" --scope "$scope" --prefilter "$prefilter" --index-dir "$index_dir" --phase "$phase" --output "$report"
python scripts/adhoc/verify_unsupported_strain_sources_20261209.py --census "$census" --scope "$scope" --prefilter "$prefilter" --raw "$raw" --phase "$phase" --report "$report" --output "$readback"
```
