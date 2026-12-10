# Task 38 signed Gram assessment

Original 3,139,355 adds one independently checked six-axis assessment to the September ledger. The versioned count is **116** and **128** originals have an observed authored review. Including the 488 historically reviewed originals gives **603** and **615** respectively. This original has no overlap with the historical 488 or the frozen ten. All 70 earlier sparse ledger rows match their previous values. The positive comparison row, 3,139,354, adds no review. Scientific, calibration and production admissions each increased by zero. [Previous 115/127 ledger](https://github.com/CultureBotAI/EdgeMech/pull/613)

The recorded negative target has conflicting evidence. The author judged the literature to refute it at the depth of a named group statement in the original abstract. The author personally inspected the retained abstract XML and a collection-field projection. The source-fidelity judgment records agreement between a versioned raw field and the release. Exact historical execution remains unresolved. The relation was judged correct under the taxon-to-phenotype project convention, with both strict Biolink endpoint checks failing. The later compilation row lay outside the frozen 26 inputs. The original preparation recorded two unsuccessful library retrievals and two local registrations awaiting publication. [Separate structural comparison](https://github.com/CultureBotAI/EdgeMech/pull/616)

The independent final records native completion at 07:10:27.324 UTC and the separately observed outer caller exit of zero. The exact observation time for that exit was unavailable. The verifier binds the original task and three controls, pre-reading acceptance and readback, target and comparator rows and endpoint pins, all six categories, final saved artifacts, original CLI terminal and the independent disposition. These checks add no new scientific judgment.

```sh
set -eu
MANIFESTS=docs/reviews/nonblind-census-manifests-20261209
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$MANIFESTS/48-task38.json" \
  --manifest-sha256 5afac1698f1c6b21fe7cea55f2fab813c10d3ceed633e0ae1187ecf0be6935dc \
  --previous-sha256 dbb3b0a770d9f0333640b14343e144089661344f42da1a6110ef9275fd2fa957 --out "$OUT/canary.json"
printf '%s  %s\n' 6320acb267f9dbd94b56eb5a7e021c9c01ea910cb3e558adbe248293a0a4ab0c "$OUT/canary.json" | shasum -a 256 -c -
```
