# Task 28 and Task 29 nonblind originals

Two independently completed originals extend the five verified Task 25 cases. The first brings the number of versioned six-axis originals to 96 and originals with observed authored review to 108. The second brings those counts to **97 and 109**. With the 488 dated historical originals, the two unions reach **584 and 596**. Both new originals are eligible and outside the historical 488 and frozen calibration ten. Formal scientific, production and calibration credits are zero. [Previous five-case readback](https://github.com/CultureBotAI/EdgeMech/pull/586)

The case files preserve how each assessor accessed evidence. One assessor directly inspected all four pages of a retained publication. The other recorded another reader’s account of a publication and opened zero pages. The second independent final also records a command that displayed administrative repository filenames. It found no evidence that the assessor read another case’s contents. Both independent reviewers reopened the saved six decisions. The outer exits are subsequent observations with their own receipts.

## Reproduction

Use the same private evidence root and September release directory as in the [Task 25 replay](native-task25-reviewed-originals-20261210.md). Each invocation checks the manifest chain, registered sources, physical release row, native output, independent final and caller exit.

```sh
set -eu
run_append() {
  python scripts/adhoc/append_nonblind_assessments_20261209.py \
    --root "$EVIDENCE" --release "$RELEASE" \
    --manifest "docs/reviews/nonblind-census-manifests-20261209/$1.json" \
    --manifest-sha256 "$2" --previous-sha256 "$3" --out "$OUT/$4.json"
}
run_append 34-task28-canary 09769df1ce0c0c39fdf2324b30b77f7855ec62fadde308043c79f1a3b0170539 \
  b7b735bfd0cad9c3ca8160595aedfc7cbcc23c1c0490173e4c6b2d9e90a1d5e3 canary
printf '%s  %s\n' d09948d774daf7388ba30f968442613a8e803af1611e532c98d4a16b68578e5c "$OUT/canary.json" | shasum -a 256 -c -
run_append 35-task29 a02fc6c21b13478c6efa92c9a41d1c01eef4cb16cc537345239aa53538faa55e \
  09769df1ce0c0c39fdf2324b30b77f7855ec62fadde308043c79f1a3b0170539 two-reopened
printf '%s  %s\n' 5692691ea42f8ce690612a04e5f27cb9c7a48cc6970ce4dc41b1b8067cb36241 "$OUT/two-reopened.json" | shasum -a 256 -c -
```
