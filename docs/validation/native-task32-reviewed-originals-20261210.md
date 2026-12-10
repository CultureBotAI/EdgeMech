# Task 32 original review census

Three independently checked September originals bring the [Task 31 ledger](native-task30-31-reviewed-originals-20261210.md) from 102 to 105 versioned six-axis originals and from 114 to 117 originals with observed authored review. The corresponding unions with the 488 historical originals are 592 and 604. All 57 prior sparse ledger entries and the full one-case canary are present verbatim. Each new original is disjoint from the historical 488 and the frozen ten. Scientific, calibration and production admissions remain zero.

| Original ordinal | Registered research inputs | Assessor access and independent review limits |
| --- | ---: | --- |
| 6,715,226 | 20 | The assessor read passages on physical pages 1–5 and searched pages 1–8. The independent observer retained a hold on strict input isolation after 53 unrelated manifest filenames appeared during initial traversal. The observer found no evidence that their scientific content was opened. |
| 6,780,499 | 18 | The assessor consulted registered source projections and read no primary paper. The initial traversal returned two control paths belonging to this case. |
| 6,782,628 | 19 | The assessor read no publication pages. The saved history includes a corrected startup path and a draft source-citation correction. The independent final and later addendum distinguish the native terminal from the caller exit. The separate clock correction places observation of that exit between 06:04:46 and 06:05:58 UTC on December 10. |

The independent records document three successful outer exits. The third correction cites the original caller addendum and three-case index by digest. The ledger excludes companion ordinals 6,715,225, 6,780,498 and 6,782,629. Of the 105 versioned originals, 99 use the common categories and six retain their authors' native category labels.

Use the private evidence and release roots from the predecessor and select a fresh private output directory. The first command replays one complete case and verifies its saved bytes before admitting the other two.

```sh
set -eu
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/39-task32-canary.json \
  --manifest-sha256 11f3afe1a452eedde33e48e9b0eeeb5e0c4b60994a62d4b122b4a813c2b8407d \
  --previous-sha256 3590d6d1c95c004b3705c096c97e1d55970585468426e21d354e7a35db6f1765 \
  --out "$OUT/task32-canary.json"
printf '%s  %s\n' b9e946c06e39ea7d545d9f1d82313e8df38c10093955e6caf489e0d160c7561a "$OUT/task32-canary.json" | shasum -a 256 -c -
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" \
  --manifest docs/reviews/nonblind-census-manifests-20261209/40-task32-remaining.json \
  --manifest-sha256 1b9291718b8d1f96441d4649b678e8ed032b212a4ba1576e4459d2bf934e47ec \
  --previous-sha256 11f3afe1a452eedde33e48e9b0eeeb5e0c4b60994a62d4b122b4a813c2b8407d \
  --out "$OUT/task32-three.json"
printf '%s  %s\n' aece86512ca5974717baa4f85bb2bd0a5fa12090f4506bfc013356e2951ac54d "$OUT/task32-three.json" | shasum -a 256 -c -
```
