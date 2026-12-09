# Historical transform assessments and September release provenance

Of the 100 November 12–13 assessments, 94 name producer directories where the November 9 and 10 file-size observations differ from the September merge inputs. The other six name LPSN API. Its recorded size and row count match September, and its November content digest remains unknown. The retained receipts do not establish which exact November producer bytes reached each sampled assessment through the intermediate Parquet files. The release baseline gains zero historical assessments. The earlier graph-triple comparison found 14 without a September match, 66 with one, and 20 with multiple matches. [Historical crosswalk](https://github.com/CultureBotAI/EdgeMech/pull/308) and [cutoff attestation](https://github.com/CultureBotAI/EdgeMech/pull/382).

## One complete historical occurrence

Canary 14 in the first retained assessment links an LPSN identifier to an NCBI taxon. The historical scientific ledger records `NOT_ASSESSABLE`. The November 15 merge preserves the sample and ledger before the proposed November 20 05:26:45 UTC cutoff. The retained origin, unordered transform index 50,354, and four original fields reproduce the assessment ID. The November 9 materializer assigned that index after an ontology exclusion join. It also assigned the global index 14,788,804. [Dated source](https://github.com/CultureBotAI/EdgeMech/pull/76).

The September merge admission binds the LPSN producer before and after the merge. Its successful run names the same source-admission envelope, exact configuration, graph manifest and edge-member digest. The taxonomy triple occurs once in that producer at one-based ordinal 8,503 and once in the released graph at eligible ordinal 8,167,948. All eight producer fields agree with the retained case, including its blank publications field. All 17 overlapping retained and release fields agree. The other 13 of the 30 release columns are absent from the retained source record. Retrospectively enriched references are separate from the producer fields. A second reader recovered the release occurrence ID and digest from the frozen census, read the original producer bytes, and verified the scope bit. [Selected release scope](https://github.com/CultureBotAI/EdgeMech/pull/315).

The November source profile counted 156,157 LPSN rows with zero ontology overlap. Two contemporary observations of the materializer's source path record 17,971,411 bytes. September's admitted member contains 156,204 rows and 17,976,373 bytes. These observations establish that the November path held a different file from the September producer. The exact input bytes behind the sampled historical assessment remain unverified. The two occurrence IDs, separate physical and computed ordinals, hashes, field comparisons and historical verdict are in the private canary.

## Producer inventory for all 100 retained occurrences

The November 9 directory inventory and November 10 file observation agree on byte size and modification time for each of the 13 paths used by the materializer. The November phase-one SQL profile reports the source-row count before ontology subtraction. Each September member's size and SHA-256 appear in the merge's before/after admission and its authenticated producer finalization receipt. The September counts below come from those finalization receipts. The `prego_habitat` folder belongs to the `prego` producer. No individual case outside the LPSN pilot received a new release-row or scientific assessment.

| Producer directory | Historical assessments | November rows | September rows | November bytes | September bytes | File identity |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| bacdive | 6 | 4,454,892 | 4,465,670 | 730,575,810 | 719,699,501 | Different |
| bactotraits | 6 | 87,809 | 87,856 | 9,683,917 | 9,689,088 | Different |
| gold | 6 | 765,987 | 705,750 | 100,994,598 | 84,240,957 | Different |
| gtdb | 6 | 1,471,034 | 1,471,034 | 198,268,989 | 205,479,717 | Different |
| lpsn | 6 | 156,157 | 156,204 | 17,971,411 | 17,976,373 | Different |
| lpsn_api | 6 | 165,492 | 165,492 | 18,777,095 | 18,777,095 | Unknown |
| madin_etal | 6 | 192,394 | 182,853 | 20,806,744 | 19,824,506 | Different |
| mediadive | 6 | 113,851 | 113,918 | 22,124,764 | 22,146,549 | Different |
| metatraits | 8 | 4,365,900 | 4,365,897 | 493,136,693 | 501,868,319 | Different |
| metatraits_gtdb | 8 | 3,407,919 | 3,417,267 | 411,988,527 | 413,407,100 | Different |
| microbedecoder | 20 | 511,145 | 511,151 | 186,810,179 | 186,770,150 | Different |
| prego_habitat | 10 | 237,745 | 237,745 | 60,385,450 | 58,546,315 | Different |
| rhea_mappings | 6 | 437,141 | 227,297 | 78,474,354 | 27,913,469 | Different |

The November inventory and materialization receipts do not record historical per-producer content hashes. The November 9 materializer produced `non_ontology_edges.parquet`. A separate worker consolidation produced `non_ontology_transform_edge_reviews_all_16.37M.parquet`, the review-input filename recorded by the November 12 sample. The two stages report the same 16,365,641 rows. The sample metadata says that input SHA-256 values were never computed. These links establish filenames and counts through the review stages. An immutable handoff would be needed to attribute those producer bytes to each November assessment. [Review finding #404](https://github.com/CultureBotAI/EdgeMech/issues/404).

A dated digest or immutable copy tied to that handoff would test whether the LPSN API member is bit-identical. To transfer an assessment, a separate row-level witness would still need to bind the historical occurrence, the producing row and the exact eligible original release occurrence, including the treatment of duplicates. A version-to-version occurrence map could also document specific unchanged rows in the other twelve sources.

## Reproduction

Run `trace_lpsn_historical_lineage_20261209.py` with its listed historical and release inputs. Reopen the resulting canary with `verify_lpsn_historical_lineage_20261209.py` and the original release census and scope. Run `profile_historical_transform_versions_20261209.py` with `--phase pilot`, check its LPSN metadata against the verified case, then use `--phase full` on the same inputs. Each command takes an explicit private output path and preserves existing receipts. None reads literature or dispatches scientific jobs.

| Private receipt | SHA-256 |
| --- | --- |
| LPSN case | `60165b24048aa0c2869a635ecda095827cd4b84089c3f9d4b32dfa08d5de3ac1` |
| Independent census and producer readback | `8593d5af8a45d52901bd99c9514b5fde2c5133705e1ecd25d95aa801045fbfe2` |
| LPSN-only metadata inventory, including the Parquet handoff | `b505c0d2a91761f13da70421ae9497ba917266616798ce6dd4a0d2c7d800f085` |
| All 13 producer inventories, including the Parquet handoff | `6711320be69ae91483ec6a2276f7d81e12840ee4598cfff00ba7adf844f23e63` |
