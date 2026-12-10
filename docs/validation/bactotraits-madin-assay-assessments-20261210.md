# BactoTraits, Madin and assay-metadata assessments

The three independently finalized M5 cases bring observed authored review to **98 distinct eligible September originals**, including **86 with versioned six-axis assessments**. Of these, 80 use the common categories and six retain the native vocabulary. One previously reviewed original overlaps the historical minimum of 488, giving **585** with either authored or historical review and **573** with either versioned or historical review. None of these three additions overlaps the historical 488 or the frozen calibration ten. All three formal credit counts remain zero. [Prior 95-case cutoff](https://github.com/CultureBotAI/EdgeMech/pull/565)

| Original | Source and scope | Authored claim, literature and relation |
| ---: | --- | --- |
| 160,339 | BactoTraits encoded the rod-shaped cell observation for SE10. M1 read the two original paper pages. M5 verified the 19 registered source files and recorded zero PDF pages read. The author used the project convention as the primary relation standard and retained the strict Biolink failures. | Supported as stated, supports, correct under the project convention. |
| 295,081 | Madin recorded an oxygen classification for *Oenococcus oeni*. The original Pasteur source row has an empty source citation represented by `NA`. The assessment records conflicting evidence and distinguishes the released RO predicate mapping from the class-level project convention. Its 24 registered inputs preceded later operator access to Garvie's paper. | Conflicting evidence, partial, incorrect. |
| 2,907,487 | Assay-metadata assigned an exact enzyme identity to a kit well. The native assessment of the September mapping used the 16 registered v02 files. It records an incorrect object node and an insufficiently supported exact assignment. Later operator access to an English manufacturer insert belongs to a different evidence stage. | Insufficient evidence, partial, correct under the assessor's stated basis. |

All three authors judged source fidelity supported. The private ledger retains their six individual categories, relation standards, evidence locators and limitations. Each independent final verified the saved artifacts before the observed process exit was available. The subsequent addenda bind those same finals to exit 0 for callers 64720, 40797 and 98525 respectively.

## Reproduction

Use the private evidence and September release roots from the prior cutoff. Run the maintained append with a fresh output path for each command and reopen the first result before proceeding.

```sh
M=docs/reviews/nonblind-census-manifests-20261209/26-bactotraits.json
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$M" \
  --previous-sha256 74aa1e08244603bfc62b8f3873fa4f35c6986f10d1057b0ec7878ea69880fefb \
  --manifest-sha256 f99500039074ff9aaefb6bd0419658be240df3df8a46c26d62a5d303108f9668 \
  --out "$OUT/canary.json"
shasum -a 256 "$OUT/canary.json"
```

The 226,198-byte canary has SHA-256 `731d838c9a480bc5b24b8d7289c465546dac42ebade5347601927aef0a02bfa8`.

```sh
M=docs/reviews/nonblind-census-manifests-20261209/27-madin-assay.json
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$M" \
  --previous-sha256 f99500039074ff9aaefb6bd0419658be240df3df8a46c26d62a5d303108f9668 \
  --manifest-sha256 d396eed019f383764efed75636c35c184752f8bbfed3a5cdd1de797b5aa31c58 \
  --out "$OUT/full.json"
shasum -a 256 "$OUT/full.json"
```

The 247,576-byte full result has SHA-256 `3065c232caffd0690c729723f0a8ee62d3ce4ee4855039d8c150939119756241`. Every prior sparse row and the entire new canary entry match their previous readbacks.

The tracked table authority records the field locations in the native files for each accepted format. The validator reconstructs the ordered September header and row, compares the declared control and input hashes, verifies the original six decisions and confirms the measured size and SHA-256 of each signed-off output. Research files are represented by their authenticated inventories and the recorded access of their respective owners. The separately retained source and operator evidence can be reopened for any new case-specific review.
