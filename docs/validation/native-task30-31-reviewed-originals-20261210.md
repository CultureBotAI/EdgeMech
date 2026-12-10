# Task 30 and 31 original review census

One newly completed Task 30 original brings the [previous ledger](native-task28-29-reviewed-originals-20261210.md) to 101 versioned six-axis originals and 113 originals with observed authored review. The unions with the historical 488 reach 588 and 600. All 55 previous sparse records are identical. The original has no historical or frozen-ten identity overlap. Its paired comparator has no entry. Scientific, calibration and production credits are zero.

The assessor inspected eight pages. The independent observer verified the saved decisions, all seven output artifacts and the native terminal. The outer caller exited successfully after the terminal. A finding and its later addendum retain a hold on pre-use provenance for four inline checks. The accepted source-fidelity assessment concerns compatibility with the source and producer. The exact historical contributor remains unresolved.

Set `EVIDENCE`, `RELEASE` and `OUT` to the same private roots used in the previous ledger. Use a new output directory for each replay.

```sh
set -eu
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/37-task30-canary.json \
  --manifest-sha256 6d1017a582f7f75ff2025373fd01728c61385ac9789f1a823339b29abd74bfc2 \
  --previous-sha256 395d154bddec06ea1e8f1112b2a26f4730da784e4df7792b54df49e7d6e8f74d \
  --out "$OUT/task30-canary.json"
printf '%s  %s\n' fa894824e1b46411ce5022bf086cad57b7a7f703a541da841a921776c1994148 "$OUT/task30-canary.json" | shasum -a 256 -c -
```
