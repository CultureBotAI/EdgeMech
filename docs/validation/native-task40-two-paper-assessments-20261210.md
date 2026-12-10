# Two original assessments in Task 40

Two native assessors reviewed distinct September occurrences using the same primary paper. Original 3,109,989 increased the prior coverage to 118 versioned six-axis originals and 130 originals with any observed authored review. Original 3,118,172 increased it to **119 and 131**. Their respective unions with the 488 historical originals are **606 and 618**. Neither new original overlaps the 488 or the frozen ten. The two original assessments add zero formal scientific, calibration or production credit. [Prior cumulative ledger](https://github.com/CultureBotAI/EdgeMech/pull/618)

The first assessor read text on physical pages 1, 2, 3, 6 and 7. The second read pages 1, 3 and 7 and inspected bounded rendered portions of pages 3 and 7. Both recorded support for the shape of their own isolate. Both retained the strict Biolink domain and range discrepancies alongside the project-convention relation judgment. Their source-fidelity judgments concern released-row and retained-field agreement. Historical generating inputs remain unresolved.

The first assessor's prefinal provenance file contained a shortened model-input digest. The assessor detected and corrected it before the terminal readback. The CLI retains the original write and correction. The independent reviewer documented the lack of a separately saved beforeimage. For the second original, the independent final recorded native completion and left the outer exit open. The subsequent coordinator checkpoint binds the observed exit, tool, original, native completion time and independent final digest. Both outer callers exited zero.

## Private replay

Use the evidence root containing the original cumulative inputs and both registered case bundles. The release root supplies the original manifest and full edge member. With the repository environment active, run the following from the worktree.

```sh
set -eu
MANIFESTS=docs/reviews/nonblind-census-manifests-20261209
APPEND=scripts/adhoc/append_nonblind_assessments_20261209.py
python "$APPEND" --root "$EVIDENCE" --release "$RELEASE" \
  --manifest "$MANIFESTS/50-task40-canary.json" \
  --manifest-sha256 f814a68098ecbc10f0ce45cdc267a0f04f8b5482ebcc9a529e295b62c4f130c6 \
  --previous-sha256 9784dccfc137219f0cb79ca58a391a806dda6784a66afd3ebd1f4e07ab90d8d5 --out "$OUT/canary.json"
printf '%s  %s\n' 625ad6a773b772ad37d6d5bd5d4bff769a861f574d16340c535adb93b4ce1bff "$OUT/canary.json" | shasum -a 256 -c -
python "$APPEND" --root "$EVIDENCE" --release "$RELEASE" \
  --manifest "$MANIFESTS/51-task40.json" \
  --manifest-sha256 40af6509397dcd504b6be1dbd1f68cad454f37598a3a31c49913e7e12f81c4cf \
  --previous-sha256 f814a68098ecbc10f0ce45cdc267a0f04f8b5482ebcc9a529e295b62c4f130c6 --out "$OUT/full-two.json"
printf '%s  %s\n' d08a93c0a68bd9dcae86f348f3e00bf1425fe61c7791619c7eedcbe30c37b1d4 "$OUT/full-two.json" | shasum -a 256 -c -
```

The original 72 sparse rows, including the Task 39 metadata correction, are identical in the 73-row pilot. Removing only 3,118,172 from the final 74 sparse rows reproduces all 73 pilot rows.
