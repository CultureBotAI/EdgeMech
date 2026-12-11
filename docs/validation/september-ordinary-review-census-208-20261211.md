# September ordinary review census after the five-case M5 return

Two public M5 records provide the missing authorship evidence for six distinct BacDive originals. One records an earlier ordinary completion. The second reports five subsequent completions. Each links a saved assessment, a native final, an independent source and artifact check, and an independent native execution check. M1 verified the returned public files against their expected hashes and matched the six occurrences to release rows, selected-scope bits and census shards.

| Evidence for distinct eligible originals | Previous | Updated |
|---|---:|---:|
| Individually documented authored assessment | 202 | **208** |
| Historical review | 488 | 488 |
| Present in both | 1 | 1 |
| Authored or historical review | 689 | **695** |
| Further public-only completion records | 4 | 4 |
| Distinct originals across these evidence levels | 693 | **699** |

All six assessed cases had six axes, 19 required details and a recorded caller exit of zero. The independent checks retain the limits of the source material supplied to the reviewers. One reviewer used an extra read-only display command. In another case, a first comparison failed and a corrected comparison passed against the same saved bytes. The report preserves both dispositions. The public status files do not expose the reviewers’ individual rating choices. The separate inventory of 155 versioned assessments therefore stays at 155.

Among the 4,518,786 eligible BacDive originals, 166 now have individually documented authored assessments, and 243 have authored or historical review evidence. Across all eligible sources, 16,044,053 of the 16,044,752 originals fall outside the current 699-original inventory. Other sessions can have completed work for which M1 has yet to receive individual evidence. The calculation adds zero formal calibration or production credit.

## Verification

The command reads the pinned 693-original census, the six independently checked physical identities and both public status documents. It reopens the earlier one-case return first. After inspecting the persisted pilot, run the full population from the same entry point with `--verified-pilot`. The previous census and new evidence have different inputs and each remains available for reproduction.

```sh
set -- --root "$EVIDENCE_ROOT" --census "$CENSUS" --previous "$PREVIOUS" \
  --pilot-physical "$ONE_PHYSICAL" --prior-status "$EARLIER_PUBLIC"
python scripts/adhoc/extend_ordinary_census_208_20261211.py "$@" --pilot --out "$OUT/pilot.json"
jq '.newly_enrolled | length' "$OUT/pilot.json"
python scripts/adhoc/extend_ordinary_census_208_20261211.py "$@" --physical "$PHYSICAL" --five-status "$FIVE_PUBLIC" \
  --verified-pilot "$OUT/pilot.json" --out "$OUT/full.json"
```
