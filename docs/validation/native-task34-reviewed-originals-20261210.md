# Task 34 original review census

Three independently checked September originals bring the [Task 33 ledger](native-task33-reviewed-originals-20261210.md) to **110 versioned six-axis originals** and **122 originals with any observed authored review**. The corresponding unions with 488 historical originals are 597 and 609. All 62 previous sparse entries and the complete one-case canary match. The three newcomers have no historical-488 or frozen-ten overlap. Scientific, calibration and production admissions remain zero.

| Original ordinal | Assessor’s personally inspected paper evidence | Native terminal, December 10 UTC | Original outer exit |
| --- | --- | --- | --- |
| 3,436,109 | Selected passages and captions on physical pages 1–5 and 8 of nine, plus a search within the paper | 06:25:24.277 | 0 |
| 3,087,054 | Selected passages across all six physical pages, including the caption distinguishing the studied isolates | 06:25:18.360 | 0 |
| 3,076,343 | Physical pages 1 and 4 of five, including Table 1, its column headings and the strain description | 06:26:09.565 | 0 |

Each owner received the original task plus the exact three expected control digests. Before inspecting evidence, each owner checked the 23 registered files and reopened a measured acceptance. The census verifies the saved output digests, all six author selections, the registered release row and both endpoints, the 13-column producer projection, and each independently recorded native terminal and caller exit. The paper reads used text and captions. The reports make no quantitative image measurements.

For 3,076,343 the original independent review held two node-version descriptions that interpreted a column count as a release day. The author removed only the leading day from those two strings in a later turn. The verifier matches the correction report’s session to the original assessor and checks that the two turns have distinct identifiers. The independent reviewer verified both replacements against the intact original assessment. The ledger keeps the original judgment and both dated dispositions. The correction adds zero scientific versions and zero originals.

Set `EVIDENCE` and `RELEASE` to the private roots used for Task 33 and use a new private `OUT` directory.

```sh
set -eu
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/43-task34-canary.json \
  --manifest-sha256 9b0bc4573582e95b9a90eafefc43b3f2a75a324c9d2b6579606d17ec09d401d6 \
  --previous-sha256 ea89b9dfe6676a547a9cb11fdd6cbbc30ce26f7095b0f9b1778ea356d2d2db60 \
  --out "$OUT/task34-canary.json"
printf '%s  %s\n' b095f12b7c60800252cda38d957cf2df891942a53652270ca996612571aee4f7 "$OUT/task34-canary.json" | shasum -a 256 -c -
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/44-task34-remaining.json \
  --manifest-sha256 9b1db99b7a64041fea4126ad16c69f234200baaaa4154dd10d973aee873cfdb7 \
  --previous-sha256 9b0bc4573582e95b9a90eafefc43b3f2a75a324c9d2b6579606d17ec09d401d6 \
  --out "$OUT/task34-three.json"
printf '%s  %s\n' 610f974b0f1ccfd05efe8f697bf462476d44017452faae7a8e1edc2abe20621c "$OUT/task34-three.json" | shasum -a 256 -c -
```
