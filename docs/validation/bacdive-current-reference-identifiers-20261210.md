# Current DSMZ identifiers for the September BacDive compiler references

On December 10, 2026, DSMZ returned one distinct DOI for each of the 3,527 earlier reference numbers enrolled in the frozen BacDive trait records. The original query supplied only numeric reference IRIs. Both the identifier literal and the DOI URL agreed for each response. The returned properties supplied zero PubMed identifiers. On 11,136 of 11,154 September occurrences, the field's earlier reference numbers lead to a single current DOI. The other 18 occurrences have two historical references and two different current DOIs. [DSMZ BacDive endpoint](https://sparql.dsmz.de/bacdive/) · [Frozen reference-number cohort](https://github.com/CultureBotAI/EdgeMech/pull/794)

| Comparison on the original field | Distinct occurrences |
| --- | ---: |
| One current DOI and the same DOI in the frozen subject strain's bibliography | 10,820 |
| One current DOI and no matching DOI in that bibliography | 316 |
| Two current DOIs, both in the subject strain's frozen bibliography | 5 |
| Two current DOIs, one in that bibliography | 13 |

Fifty-five current DOI strings, linked to 168 originals, are absent from all 84,671 literal DOI keys in the frozen reference and bibliography inventory. The other 3,472 identifiers each match a distinct PMID in the separately retained Europe PMC register. These PMIDs come from the MED records. The graph lookup dates the current correspondence between a number and a paper. It supplies no historical assignment date or article-text evidence for a strain's phenotype. [Raw DOI roles](https://github.com/CultureBotAI/EdgeMech/pull/747) · [Retained MED identities](https://github.com/CultureBotAI/EdgeMech/pull/670)

Among the earlier 3,267 strain-, trait- and paper-matched compilation occurrences, 3,260 have the same single DOI in the current lookup. Three have the compilation DOI among two current targets. Four have a different single DOI. Three of those four carried the literal compilation value `10.1099/ijs.0`. The comparison preserves that value and the longer current DOI separately. Each of the 106 earlier same-record resolutions and 32 alternate-record resolutions agrees with its own current DOI. The numerical reference may now help a reviewer find the primary article even when the compilation comparison lacked a usable paper. [Compilation study and frozen field comparison](https://github.com/CultureBotAI/EdgeMech/pull/775)

## Reproduction

Use the four scripts in `scripts/adhoc/` named `resolve_current_bacdive_reference_ids_20261210.py`, `join_current_bacdive_reference_ids_20261210.py`, `register_bacdive_reference_responses_20261210.py` and `bundle_bacdive_reference_responses_20261210.py`. The saved private source directory contains the actual query, response and retrieval receipt for each request. The source-lookup reader replays those files by default. The optional `--acquire` requests only missing members. Run the one-reference check before supplying `--verified-pilot` for the complete roster. For the occurrence comparison, the control is physical ordinal 3510386. Supply the frozen reference ledger, compilation comparison, typed DOI mentions and exact lookup digest. The ordinary library archive contains bibliographic source material and its retrieval records.

| Persisted result | SHA-256 |
| --- | --- |
| Frozen reference-number population | `d8fb886ef38fe9f856f3025ea5e1d8a79d4d356541a7fb01e8d143738c2f4823` |
| One-reference current lookup | `486d10b399651eda63754efc2366eb7b1e90b1d421137530f7631d543d84108c` |
| Complete lookup, 112 requests from 20:36:22 through 20:40:01 UTC | `7240896de3e6c365b49df321adad69bb99b772f2609229c8e952d4208fdbd39c` |
| One-original occurrence comparison | `400fbca98889c967d673d682dcb3d9a38de78499d01a0c5565edc3c612d0ab94` |
| Complete occurrence comparison, 11,154 distinct rows | `4c0967b89ad1e4843a1351a88d13f83af0aac45400b9c077df61ced98b44108b` |
| Compressed transfer archive, 336 verified members and 140,748 bytes | `24a594fa1b32f7dea305dd5614adaecda63f767388279595022f7737146ccc08` |

The first full occurrence replay stopped because the older comparison records the numeric strain-record index only when it has a dataset article DOI. The corrected procedure recovers it from every field pointer on the occurrence and checks any explicit index. Independent comparison found zero differences across the 11,172 combinations of occurrence and candidate DOI, including empty bibliography matches. Source registration also reopens the canonical library record and checks its recorded query identity, object and provenance. The archive can be transferred with one library selection. Individual scientific assessment and production admission remain separate. [Frozen owner correction](https://github.com/CultureBotAI/EdgeMech/issues/796) · [Registration verification](https://github.com/CultureBotAI/EdgeMech/issues/797)

BacDive provides the underlying reference metadata under CC BY 4.0. Source attribution is to the Leibniz Institute DSMZ and the BacDive team, Schober and colleagues, *BacDive in 2025: the core database for prokaryotic strain data*. The saved query digests describe actual request bytes. The library's parameter fields summarize those requests. [BacDive attribution and terms](https://bacdive.dsmz.de/about)
