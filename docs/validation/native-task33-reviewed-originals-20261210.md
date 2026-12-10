# Task 33 same-owner continuations

Two independently completed nonblind assessments bring the [preceding census](native-task32-reviewed-originals-20261210.md) to **107 versioned six-axis originals** and **119 originals with observed authored review**. The unions with the historical 488 are **594** and **606**, respectively. All 60 prior sparse entries are present verbatim. The two new original identities are disjoint from the historical 488 and frozen ten. Formal scientific, calibration and production admissions remain zero.

| Original | Registered research files | First refused native terminal (UTC) | Resumed acceptance (UTC) | Resumed native terminal (UTC) |
| --- | ---: | --- | --- | --- |
| 6,895,178 | 18 | 06:12:39.191 | 06:18:31 | 06:21:34.287 |
| 7,044,269 | 19 | 06:12:55.125 | 06:19:12 | 06:22:39.259 |

On December 10 each original owner refused its first issuance before scientific inspection because the expected control hashes were missing. Checkpoint 391 records two original outer CLI exits of zero. Each owner later received the three existing task, registration and input-manifest hashes in its existing thread. Both owners measured and reopened acceptance before inspecting their assigned source files. The independent finals checked the subsequent saved categories and resumed native terminals. The recorded outer exit for each resumed turn is null. The existing CLI events and saved CLI final still belong to the original refusal.

Both assessors personally inspected registry or citation metadata and recorded zero primary-paper pages or abstracts read. Case-specific source fidelity refers to the recorded field or sign. The original release's exact historical generator remains unresolved. Companion ordinals 6,895,177 and 7,044,268 served as context and receive zero count.

The one-case private readback reached 106 versioned and 118 authored originals before the second case was replayed. Run both commands from the repository environment with the same private evidence and release roots as the predecessor, using a new output directory.

```sh
set -eu
python scripts/adhoc/append_nonblind_assessments_20261209.py \
    --root "$EVIDENCE" --release "$RELEASE" \
    --manifest docs/reviews/nonblind-census-manifests-20261209/41-task33-canary.json \
    --manifest-sha256 8c151f566ffc60dadd120608fe5e6483888d06f6573babb020caa30614ee9693 \
    --previous-sha256 1b9291718b8d1f96441d4649b678e8ed032b212a4ba1576e4459d2bf934e47ec \
    --out "$OUT/task33-canary.json"
printf '%s  %s\n' 14ccdc57404413132188b77d09550710f7202a0d4d793c379813e8201bb4280e "$OUT/task33-canary.json" | shasum -a 256 -c -
python scripts/adhoc/append_nonblind_assessments_20261209.py \
    --root "$EVIDENCE" --release "$RELEASE" \
    --manifest docs/reviews/nonblind-census-manifests-20261209/42-task33-second.json \
    --manifest-sha256 ea89b9dfe6676a547a9cb11fdd6cbbc30ce26f7095b0f9b1778ea356d2d2db60 \
    --previous-sha256 8c151f566ffc60dadd120608fe5e6483888d06f6573babb020caa30614ee9693 \
    --out "$OUT/task33-two.json"
printf '%s  %s\n' 9b8891d4fe5de768b11736d4c4a7d93fe4017959ce738ee723ee670ea8eb998f "$OUT/task33-two.json" | shasum -a 256 -c -
```
