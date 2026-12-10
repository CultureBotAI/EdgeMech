# Tasks 38 and 39 signed Gram assessments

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

Original 6,659,728 brings the total to **117 versioned six-axis originals and 129 with an observed authored review**. Their unions with the 488 historical originals are **604 and 616**. The previous 71 sparse rows match the one-case ledger. The second comparison row, 6,659,729, contributes zero originals. Neither new target occurs in the historical 488 or frozen ten. Formal scientific, calibration and production credit each increased by zero.

The second author assessed the positive target, recorded conflicting source evidence and judged the literature to refute that target at indexed-abstract depth. The observer verified 27 named inputs, including two ontology snapshots with identical bytes. The author read a 1,264-byte abstract. The independent scope excludes article pages and individual assay records. The relation and source-fidelity judgments retain their respective limits under the project convention and the unresolved historical generation path. The observer accounted for truncated diagnostic output by checking the missing items separately and verified the original readback keys after an unsuccessful optional-key probe.

The author saved the completion at 07:27:28 UTC. The native terminal recorded 07:27:45.532 UTC. The final observer attributed caller 29878, exit 0, to the root's separate observation. There is no precise outer-exit clock in that receipt. The author copied only 60 characters of the edge-member digest into the assessment. The runnable ledger preserves that field, independently checks the actual September member and original row, and carries the discrepancy alongside the original assessment. [Member-digest finding](https://github.com/CultureBotAI/EdgeMech/issues/622)

After verifying the first original using the command above, append the second and check its private readback.

```sh
set -eu
MANIFESTS=docs/reviews/nonblind-census-manifests-20261209
printf '%s  %s\n' 6320acb267f9dbd94b56eb5a7e021c9c01ea910cb3e558adbe248293a0a4ab0c "$OUT/canary.json" | shasum -a 256 -c -
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$MANIFESTS/49-task39.json" \
  --manifest-sha256 9784dccfc137219f0cb79ca58a391a806dda6784a66afd3ebd1f4e07ab90d8d5 \
  --previous-sha256 5afac1698f1c6b21fe7cea55f2fab813c10d3ceed633e0ae1187ecf0be6935dc --out "$OUT/full-two-corrected.json"
printf '%s  %s\n' 955df29af34740f1f96de25baaaa4d387acfd97829f295b15efb8ea622f679cb "$OUT/full-two-corrected.json" | shasum -a 256 -c -
```

The original two-case report at `ed4b550` has SHA-256 `c6c7f7a7496fb9b8a3c71556c73c9158f8e01fef6a6baa07575783398d934879`. An operator saved a separate member correction at 07:44:34 UTC, after the original final review. The independent reviewer measured its readback at 07:45:17.377027 UTC. The updated file adds only the correction references and disposition. All original scientific versions, categories and counts match the earlier report. The replay also checks the exact CLI lines for all 27 named reads against their independent observation and requires each to start after the acceptance was saved, reopened and hashed. [Independent ordering finding](https://github.com/CultureBotAI/EdgeMech/issues/623)
