# Six native nonblind assessments across Tasks 41, 42, 44 and 45

The September release now has **126 originals with versioned six-axis assessments and 138 with observed authorship**. Combining each group with the 488 historical originals gives **613 and 625 distinct originals**, respectively. Six eligible originals entered after the 120/132 cutoff. All six fall outside the historical 488 and the frozen calibration ten. The scientific, production and calibration admission counts each increased by zero. [Previous cutoff](https://github.com/CultureBotAI/EdgeMech/pull/629)

| Native task | September original | Comparison-only original | Assessor’s literature category |
| --- | ---: | ---: | --- |
| 41 | 7,095,034 | — | SUPPORTS |
| 42 | 3,231,505 | 3,231,506 | PARTIAL |
| 44 | 4,524,668 | 4,524,669 | PARTIAL |
| 44 | 4,525,635 | 4,525,634 | PARTIAL |
| 45 | 3,192,625 | 3,192,626 | UNAVAILABLE |
| 45 | 3,224,935 | 3,224,941 | PARTIAL |

The Task 41 assessor read the registered paper. Task 42 records 21 whole files and six projections among 27 inputs, with no article body read. Both Task 44 reviewers worked from the source packet and attributed the primary-paper reading to M1. The Task 45 negative and positive originals keep their respective native source depths. Separate operator references identify the two later M1 paper readings. Each comparison-only row contributed zero reviews.

All six original CLI streams end in a completed turn and the saved final message. The Task 41 and first Task 44 reports qualify omissions in the assessors’ own acceptance records. The second Task 44 final also preserves an acceptance metadata omission. The Task 44 outer-caller observation at 07:57:31 UTC is separate from the two native terminal times. The final Task 45 observer recorded the native terminal at 08:03:09.107 UTC and a pending outer-caller result. Each original keeps its authored strict-model and project-convention interpretation.

## Private replay

Use the private evidence root, the September release directory and a new private output directory. The numeric manifests add the single original first, then the other five. The second run verifies the full manifest chain. The private receipt references additional M1 source notes and the Task 44 coordinator observation under their separate roles.

```sh
set -eu
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/53-task41.json \
  --manifest-sha256 1144be878f15756dd6192952d4981a69d57bcd906b9c18021b75557f54983c1d \
  --previous-sha256 cd1c8506153728782ab2f336cc622f6c9f34cd14f3abfee2246c124a7bf7711a --out "$OUT/one.json"
printf '%s  %s\n' cc7fe1eb52227cf8c896b7852a6f93161f98af1f02c7480ef29d9fba39fe05fd "$OUT/one.json" | shasum -a 256 -c -
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/54-task42-44-45.json \
  --manifest-sha256 157a85b48c95a26ed73a1d06e48b21c2e9ba388749dd487ba0d0cf90a0b85c8e \
  --previous-sha256 1144be878f15756dd6192952d4981a69d57bcd906b9c18021b75557f54983c1d --out "$OUT/six.json"
printf '%s  %s\n' a57e396bd125998b8621405bf6d6ecee1937d4424ef08f52df64831527b5938a "$OUT/six.json" | shasum -a 256 -c -
```
