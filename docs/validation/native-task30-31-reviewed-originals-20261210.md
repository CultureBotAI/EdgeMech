# Task 30 and 31 original review census

Two newly completed originals bring the [previous ledger](native-task28-29-reviewed-originals-20261210.md) to 102 versioned six-axis originals and 114 originals with observed authored review. The unions with the historical 488 reach 589 and 601. The first one-case replay reached 101 and 113, with unions of 588 and 600. All 55 previous sparse records are identical. Neither new identity overlaps the historical 488 or frozen ten. Both paired comparators are outside the ledger. Scientific, calibration and production credits are zero.

The Task 30 assessor inspected eight pages. The independent observer verified the saved decisions, all seven output artifacts and the native terminal. The outer caller exited successfully after the terminal. A finding and its later addendum retain a hold on pre-use provenance for four inline checks. The accepted source-fidelity assessment concerns compatibility with the source and producer. The exact historical contributor remains unresolved.

The Task 31 assessor used the 19 registered research inputs. Its independent final confirms the saved categories and native terminal and retains a hold for the missing measured acceptance. The only measured clock in the completion record is the closing readback. A subsequent addendum binds the original final and attributes the successful outer exit to the coordinator. The author cited one node-description cell and supplied an interpretation. The replay checks the cited location against the registered node and ontology definition and verifies the other 12 object cells and all 13 subject cells directly. The later producer replay and operator-only paper follow-up have separate provenance.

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
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/38-task31.json \
  --manifest-sha256 3590d6d1c95c004b3705c096c97e1d55970585468426e21d354e7a35db6f1765 \
  --previous-sha256 6d1017a582f7f75ff2025373fd01728c61385ac9789f1a823339b29abd74bfc2 \
  --out "$OUT/task31-two.json"
printf '%s  %s\n' 6ccf58ce7bd52a1762b21c60a070fb22968517a77a6db16a9514787960cdddc5 "$OUT/task31-two.json" | shasum -a 256 -c -
```
