# Task 46 nonblind assessment coverage

Five independently checked September release originals increased versioned six-axis coverage from 126 to **131** and observed authorship from 138 to **143**. Including the historical 488 gives **618** and **630** distinct originals, respectively. All five are eligible and disjoint from the historical 488, the frozen calibration ten and the preceding census. Formal scientific, calibration and production admissions each increased by zero. [Previous census](https://github.com/CultureBotAI/EdgeMech/pull/630)

All five assessors saved a supporting literature category. The independent reviewers verified contiguous portions of the articles for three cases. Two of those rely on a reported group finding and documented membership of the target strain. Two other assessments used selected matching words or sorted projections from PDFs, which leave the surrounding passage unverified. The original judgments retain the strict Biolink and project-convention interpretations. Later operator acquisitions and readings remain outside the five assessors’ recorded access.

Each assessment has an independently observed native terminal. Separate coordinator receipts report five outer exits of zero. One independent final was saved while its outer status was still pending. In two cases the coordinator reported a shared interval in which it observed the exits. The precise process-finish times were unavailable.

The single-original run preceded the full five. The verifier reopened 109 private case artifacts, checked the registration, input manifest, saved decisions, release row, endpoint records and the available native and independent receipts, and attached the later coordinator observations with their source. All 81 preceding sparse rows and the 45-original anchor retain their prior assessment history.

## Private replay

Supply the private evidence root, the September release directory and an empty private output directory. The manifests use the same append command for both populations.

```sh
set -eu
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/55-task46-canary.json \
  --manifest-sha256 738288ea20729321d9fba045727e7119305830e6accae4ffbee3d68387c9df6f \
  --previous-sha256 157a85b48c95a26ed73a1d06e48b21c2e9ba388749dd487ba0d0cf90a0b85c8e --out "$OUT/canary.json"
printf '%s  %s\n' 33ce5f0682a4edc1405de12b13f8650289161ba809d040e38d4ede224c1e5e1d "$OUT/canary.json" | shasum -a 256 -c -
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/56-task46-five.json \
  --manifest-sha256 e8062da4ef4f3eb43deb3b9e756b9ebf745894c37f82d5dd64195c67a731c6de \
  --previous-sha256 738288ea20729321d9fba045727e7119305830e6accae4ffbee3d68387c9df6f --out "$OUT/full.json"
printf '%s  %s\n' 4aa12021263b2bdda2f3f36a38c3fa3bbd957b3892e6d36e9648fd39800a73bb "$OUT/full.json" | shasum -a 256 -c -
```
