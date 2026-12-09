# Original article citations recovered from compact strain deposits

Among the 3,702 eligible September BacDive cell-shape occurrences that cite the Barberán compilation, 670 additional occurrences match a unique compilation row under the compact-deposit rule. Of these, 346 previously had no candidate row and 324 had insufficient corroboration. Five of the 670 already had the same occurrence–DOI pair through a separate raw cross-reference. The audit preserves 595 earlier compilation associations and records individual hold reasons for the remaining 2,437 occurrences. [Earlier literal matches](https://github.com/CultureBotAI/EdgeMech/pull/367) · [Raw cross-references and cocci spelling](https://github.com/CultureBotAI/EdgeMech/pull/369)

| Distinct measure | Previous | Added | Combined |
| --- | ---: | ---: | ---: |
| Eligible occurrences with an original-article lead | 620 | 665 | 1,285 |
| Original-article DOI keys | 560 | 603 | 1,163 |
| DOI keys including direct field citations | 3,453 | 602 | 4,055 |

The 670 matches yield 608 distinct DOI keys. The same BacDive record also lists the computed DOI in a reference or bibliography for 659 occurrences. Five raw cross-references resolve to the computed DOI and 665 occurrences retain unresolved cross-references. Each recovered occurrence keeps every original field/reference owner, the dataset row and article DOI literal, and every typed DOI mention from the raw record, including database record DOIs. This lookup adds zero scientific, calibration or production credit. Independent paper reviews are tracked separately. [Compiler paper](https://doi.org/10.1128/mSphere.00237-17) · [Versioned dataset](https://doi.org/10.6084/m9.figshare.4272392.v3)

### Identity and scope

The rule requires an exact taxonomic name, two corroborating accession numbers in distinct named collections, a corroborating strain designation and compatible cell shape. When the raw designation is empty, a separately listed raw alias must supply the strain designation. The two bank witnesses cannot supply this fallback alias. The helper accepts compact numeric collection codes only for the fifteen previously supported collection prefixes and HAMBI. It preserves leading zeros, exact source spellings and owner pointers. Across both inputs it checks for competing compilation rows, conflicting shared collection codes and competing raw owners under the supported spelling grammar.

Interpreting a numeric terminal `T` as a type-strain marker additionally requires positive raw type-strain status and no conflicting literal marked accession or designation in the checked raw identity fields. This interpretation applies to 269 of the 670 matches. More complex accession spellings, cross-collection aliases and other shape paraphrases retain their existing evidence limits. The sole inherited shape spelling equivalence is the `cocci`/`coccus-shaped` pair for METPO:1000668. The September graph, earlier occurrence streams and original DOI literals remain independently addressable.

### WSM2073 control

September ordinal 3,470,816 is the BacDive strain occurrence for record 133469. Raw collection labels LMG 24608 and HAMBI 3006 agree with the two marked compact deposits at Figshare file 6994457, data row 1,877. WSM 2073 separately agrees with the printed strain designation and the raw name record explicitly identifies a type strain. The dataset supplies the original article DOI. The field itself names raw reference 29081, which cites the compilation. Cross-reference 25511 has no target in that raw record. A separate nonblind assessment for this BacDive occurrence inspected pages 11–12 of the original article. The donor of the observation in the distinct GTDB species summary at 2,549,277 remains unresolved. [Original article](https://doi.org/10.1099/ijs.0.005728-0) · [Individual six-axis assessment](https://github.com/CultureBotAI/EdgeMech/pull/491)

### Reproduction

The CLI authenticates the #367, #369 and #359 private streams under `PRIVATE_ROOT`, the full raw BacDive array, the DOI catalogue used for recovered owners and the complete delivered Figshare bytes. Only six dataset columns enter the lookup. Reopen the one-case output and compare it with the previous row and original Figshare row before running the full cohort. Omitting `--ordinal` processes the 3,702 frozen occurrences. Use a new output path for each invocation.

```sh
set -o pipefail
curl -fsSL https://ndownloader.figshare.com/files/6994457 |
  python scripts/adhoc/recover_compact_shape_citations_20261209.py \
    --private-root "$PRIVATE_ROOT" --raw "$BACDIVE_RAW" \
    --ordinal 3470816 --output "$CANARY_OUTPUT"
```

| Private readback | SHA-256 |
| --- | --- |
| WSM2073 control | `19b01f605ea262e14b7e1f1c8ec9b93bd6e4bdb6f8cd439678b11f56ada5a907` |
| All 3,702 original occurrences | `905dc717d7034cd0453ef59276de32e4eabd99264a4e60fc3d4b8bc1d5bffaf5` |
