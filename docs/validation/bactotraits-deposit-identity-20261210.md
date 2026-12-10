# Reversible deposit identifiers in the BactoTraits citation census

Of the 40,003 September originals held for unresolved strain identity, **4,360 additional eligible occurrences** now have a typed reference or bibliography DOI on a corroborated BacDive record. Across these occurrences there are 640 such records and 3,129 distinct typed DOI keys, including 611 StrainInfo-pattern dataset identifiers. The named citation-context union increases from 4,618,529 to **4,622,889 of 16,044,752** eligible physical originals. A further 11,421,863 remain outside the named routes. [Previous BactoTraits census](https://github.com/CultureBotAI/EdgeMech/pull/730)

| Identifier outcome | Native CSV rows | Eligible release occurrences |
| --- | ---: | ---: |
| Corroborated strain record | 641 | 4,361 |
| At least one native token identifies only other raw records | 2,977 | 30,579 |
| At least one native token absent from the raw array, with no token assigned exclusively elsewhere | 552 | 4,682 |
| Fewer than two corroborating collection prefixes | 113 | 360 |
| Previously documented mixed row, held separately | 1 | 21 |
| **Total** | **4,284** | **40,003** |

One corroborated occurrence has a strain record without a typed reference or bibliography DOI. All 40,003 physical occurrence identities were reopened against the release and its eligibility census. The previous result identifies their native CSV lines and row digests and verifies that they fall outside the earlier named context routes. Their ordinal intersection with the 46,672 BactoTraits originals previously credited is empty.

The previous strict comparison can fail for several reasons on one row. Counting each reason independently gives the following totals.

| Previous identity check | Native CSV rows | Eligible release occurrences |
| --- | ---: | ---: |
| Native and raw taxonomic strings differ | 1,140 | 7,220 |
| Native token absent from the raw array | 847 | 7,880 |
| Native token identifies only other raw records | 2,978 | 30,600 |
| No unique literal native deposit on the target record | 2,982 | 30,617 |
| No native deposit supplied | 3 | 7 |

The source row's BacDive ID must select one physical raw record and the same catalogue entry. Every native deposit token must occur on that record. At least two tokens from different recognized collection prefixes must each occur on only that native CSV row and only that raw record across the complete frozen inputs. The code lists the qualifying prefixes and groups BCCM/LMG and IFO/NBRC for this comparison. It compares literal tokens after splitting the source's comma-separated list and trimming surrounding spaces. Absent tokens, conflicting placements and the known mixed source row have explicit dispositions. Taxonomic string differences remain recorded, including on otherwise corroborated records. These are bibliographic leads at strain-record scope. The audit establishes no phenotype provenance, paper support, new reading or scientific credit. [Historical mixed-row investigation](https://github.com/CultureBotAI/EdgeMech/issues/130)

## Reproduce

Use the previous private full report, the frozen KG checkout and the existing release eligibility and DOI catalogue inputs.

```bash
reader=scripts/adhoc/measure_bactotraits_deposit_identity_20261210.py
args=(--prior "$B/bactotraits-native-citation-lookup-20261210/full-732.json.gz"
      --kg "$KG" --census "$CENSUS" --scope "$B/selected-review-scope-v1"
      --catalog "$B/doi-full.sqlite" --verifier-receipt "$B/doi-full-readback-v2.json")
python "$reader" "${args[@]}" --ordinal 15075 --out "$PRIVATE/canary.json.gz"
python "$reader" "${args[@]}" --pilot "$PRIVATE/canary.json.gz" --out "$PRIVATE/full.json.gz"
```

The canary verified five bidirectional literal deposit tokens, with three corroborating collection prefixes. The complete command requires the canary digest and rechecks its occurrence and source record. The private canary SHA-256 is `49442d95c7ea9ef2ef0cc1f5e21001f3edc0add8f4c24e827e9e64be4d0c9d71`. The full SHA-256 is `37c0124f51f527adc03d905334b155afb1d7c7662541a40869ca6f5d563617af`.
