# Five original assessments from Tasks 35–37

Five eligible September originals bring the [Task 34 ledger](native-task34-reviewed-originals-20261210.md) to **115 originals with versioned six-axis assessments** and **127 with any observed authored review**. Their respective unions with the 488 historically reviewed originals are 602 and 614. None of the five overlaps the historical 488 or the frozen ten. All 65 earlier sparse ledger entries are preserved. Scientific, calibration and production admissions remain zero.

| Original | Assessor’s own source access | Recorded qualification |
| --- | --- | --- |
| 4,407,370 | Text from all five PDF pages | The author edited two wording details before saving the final assessment. |
| 4,442,240 | Selected text on PDF pages 1, 2, 3 and 5 of six | The frozen independent final preceded the later outer-exit observation. |
| 3,436,123 | Text on PDF pages 1, 2, 4, 5 and 6 of nine, with additional bounded searches | One search for a caption on page 3 returned no match. The author subsequently located the caption on page 5. |
| 4,391,460 | Selected text on PDF pages 1, 4, 5 and 6, and a search across the six pages | The independent final records the actual outer exit and leaves its precise observation time unspecified. |
| 6,946,173 | Selected passages, a table, its footnote and a reference in retained article XML | The saved evidence distinguishes the reviewed article from its cited primary publication. A failed optional preparation lookup was retained. |

The first three records retain their individual independent finals and the subsequent three-case outer-exit index. The last two retain outer-exit observations in their own finals. The reader checks the task delivered to each author, the registered controls, the original release row and its endpoints, saved categories and artifacts, original CLI completion and the author’s evidence scope. A native finish and an observed outer exit remain separately attributable.

Set `EVIDENCE`, `RELEASE` and a new private `OUT` directory as in the Task 34 replay. Run the first original before the five-case replay.

```sh
set -eu
MANIFESTS=docs/reviews/nonblind-census-manifests-20261209
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$MANIFESTS/45-task35-canary.json" \
  --manifest-sha256 0275d05f23654d14322a786273f510523abed83799fdb1af134696f24638f5c3 \
  --previous-sha256 9b1db99b7a64041fea4126ad16c69f234200baaaa4154dd10d973aee873cfdb7 --out "$OUT/canary.json"
printf '%s  %s\n' f1819d28770052a644369c76a843f56a3599593df01edba3086ae74ee829f9b7 "$OUT/canary.json" | shasum -a 256 -c -
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$MANIFESTS/47-task37.json" \
  --manifest-sha256 dbb3b0a770d9f0333640b14343e144089661344f42da1a6110ef9275fd2fa957 \
  --previous-sha256 3362468aaf14607634afb801b382303e5560a2903f5b37671818a7e18c1538cf --out "$OUT/full-five.json"
printf '%s  %s\n' 3f34a34490475e40a6c62938330e4bcfcb3d86c95ad801fab6a199f415514125 "$OUT/full-five.json" | shasum -a 256 -c -
```
