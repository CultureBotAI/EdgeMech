# Five M5 assessments and one M1 assessment

The December 9 append adds six distinct eligible September release occurrences to the 48 in [the preceding ledger](parallel-native-nonblind-append-20261209.md). **54 originals have six-axis nonblind assessments. At least 541 originals have a nonblind six-axis assessment or individually documented pre-cutoff review.** The dated minimum remains 488, with one overlap. None of the six additions overlaps the 488 or the frozen calibration ten. All six contribute zero formal scientific, calibration or production credit.

The M5 workers each saved their own assessment and readback. A separate reviewer examined the final six artifacts for each occurrence, including its native completion. The appender authenticates the final artifact table, writer's file bindings, registration, session and original release occurrence. The source-preparation review cited by the registration is checked separately. The M1 deposit occurrence uses its independently signed, standardized six-axis assessment. A preparation note or later paper acquisition cannot substitute for the saved assessment.

| September ordinal | Authoring route | Authored claim | Authored literature | Authored relation |
| ---: | --- | --- | --- | --- |
| 6,746,600 | M5 canary | `supported_with_qualification` | `partially_supported` | `supported_under_project_convention_only` |
| 6,559,515 | M5 | `supported` | `supported` | `partial` |
| 4,391,476 | M5 | `partially_supported` | `insufficient_for_morphology` | `supported_under_project_convention_only` |
| 3,401,987 | M5 | `unresolved` | `contradicted` | `partial` |
| 5,826,708 | M5 | `SUPPORTED_AS_STATED` | `SUPPORTS` | `CORRECT` |
| 4,442,630 | M1 | `SUPPORTED_AS_STATED` | `SUPPORTS` | `CORRECT` |

All six axes remain available by original in the private ledger. `summary.current_categories` covers 50 originals using the standardized vocabulary. `summary.native_verbatim_categories` covers the four M5 originals using their own terms. The two populations are disjoint. In particular, the four native claim judgments do not add four standardized `SUPPORTED_AS_STATED` votes. All five native rows separately retain the exact model-audit outcomes for strict Biolink 4.4.2 domain and range and the project convention. The 5,826,708 evidence is limited to the retained indexed passages and preserves the historical cache-cap incident. The 3,401,987 independent receipt preserves its process limitation and unresolved claim.

The earlier M5 canary 4,442,647 stays in its existing ledger version. Coordinator checkpoint 346 subsequently recorded its prior qualification, distinct from its earlier final independent review. The checkpoint SHA-256 is `8ab9f4b9591593204a6dad5c138402f1ff1ce1fb10b48ab5d3df5e2bdfd60b76`. The underlying canary qualification SHA-256 is `c4f1a953f7438b5df096e2ba1f193e43ccba0d9606456a195928a03f6c4ebf1a`.

## Reproduction

Use the private evidence root `B`, September release directory `RELEASE` and fresh private output directory `OUT` from the [ledger instructions](named-nonblind-six-axis-coverage-20261209.md). The same appender was used for the real 6,746,600 canary and the complete cohort. The full includes that exact canary row and all previously saved appended rows.

```sh
M=docs/reviews/nonblind-census-manifests-20261209
P=3039f15c237c77204c4c7df10fd98b96dad4dcbc861c9a0d5ffd3e5f007e0327
C=1b6dc3fa252d16078a937b6e6ffa8acbf4cc041c09c76e992a1865bc34c1a3b5
F=ac0d36d783ee40f454950604dd384a23bb703516c0df2ae7544b6f131c9ca1da
python scripts/adhoc/append_nonblind_assessments_20261209.py --root "$B" --release "$RELEASE" \
  --manifest "$M/04-native-wave-canary.json" --manifest-sha256 "$C" --previous-sha256 "$P" --out "$OUT/canary.json"
(cd "$OUT" && echo '3daedea418291154dcbffa566a5826f68755a55b866e06de1810a3ba243e71d6  canary.json' | shasum -a 256 -c -)
python scripts/adhoc/append_nonblind_assessments_20261209.py --root "$B" --release "$RELEASE" \
  --manifest "$M/05-native-wave-and-m1.json" --manifest-sha256 "$F" --previous-sha256 "$C" --out "$OUT/full.json"
(cd "$OUT" && echo '1eba3a1acf0fd4fbdfd77d8309447448d88215e28293a931dee485e38db080ed  full.json' | shasum -a 256 -c -)
```
