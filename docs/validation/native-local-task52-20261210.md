# Task52 native assessment coverage

The preceding comparison counted 164 distinct authored originals, including 152 with versioned six-axis assessments, and 651 originals with a current or historical assessment. M1 holds 154 authored originals, including 142 versioned originals. Ten additional originals have independently verified native-host receipts. [Task54 cutoff](https://github.com/CultureBotAI/EdgeMech/pull/673)

The September release check bound each Task52 original to its physical row, occurrence ID and eligibility flag. All three are outside the preceding 164, the historical 488 and the frozen ten. The single-original identity receipt has SHA-256 `d52d3f6366b971b77206afef8ecbbbbc26474218868fb7925a518a8994b9644b`. The three-original receipt has SHA-256 `e965c7c7a4a828d4143c46459f1224d4b29660ef295823f5be7910b95c39f822`. Both identity checks award zero assessments.

The coordinator’s finite projection names each original assessment, native final and individual independent final with SHA-256 values. The native reader requires the original operator index and a separate independent readback of this projection. It verifies the physical files on their original host and takes the six categories from the enrolled assessment. Its receipt records the artifact disposition, native completion time and outer exit code. All three projection rows mark the process, source and reading depth UNKNOWN and the strain scope UNRESOLVED.

The public-only independent readback verified the projection’s structure and checkpoint. At that scope the reviewer could not check six artifact hashes covering the original assessments and native finals. The native verifier separately compares those six files with the digest roster on their original host. It checks the independent readback as an opaque file with SHA-256 `3287714502d19028b5dd28b4ae37355f03b8a7300d4e21e40e8ed831e217b820` and the structured projection with SHA-256 `0582e9d5b4499b316a73627b2a650a92169f92b2f8272033c7d3fa7dd3ae189f`.

## Verified census

The first native attempt stopped at the enrolled pilot’s six `decision` fields. Once the reader supported that layout, the native run saved a one-original receipt and an independent readback reproduced its digest. The subsequent three-original receipt reproduced the entire pilot record and checked seven source files per original, including the shared authorities. The public projection and native receipts agree on all three artifact passes and successful outer exits. The process, source, reading-depth and strain-scope limits above apply to all three.

| Checkpoint | Authored originals | Versioned six-axis originals | Authored or historical |
| --- | ---: | ---: | ---: |
| Previous | 164 | 152 | 651 |
| With the Task52 pilot | 165 | 153 | 652 |
| With all three Task52 originals | 167 | 155 | 654 |

| Product | Bytes | SHA-256 |
| --- | ---: | --- |
| Native pilot | 1,318 | `6041e247aa06a44787c72dc95bfa0aac4100bb73a4c228aab41f3aeac409809c` |
| Native three | 3,481 | `2863fdcf5c46d8359911cdf4115f27673b1379f8a0beca276f04bad47235eea5` |
| Physical comparison after the pilot | 6,696 | `bde016c7d433c61ba8de59fbee68e45e365c20591ebdf7c4fcc9675412fd1504` |
| Physical comparison after all three | 7,822 | `0866717e31c954b95cade1b53c56ff9c3784d3c3204ee67ca9b73715f7bcbcb4` |

All four files reopened at mode 0600. The complete physical comparison preserves the ten previous native-only rows exactly. M1 holds 154 authored originals, including 142 versioned originals. Thirteen more originals have separate verified native six-axis receipts. New formal, calibration and production admissions are all zero.

To reproduce the comparisons, pass the previous Task51 and Task54 native receipts to `scripts/adhoc/compare_native_local_assessment_delta_20261210.py` using separate `--receipt PATH SHA256` arguments, along with the maintained M1 evidence root and September release directory. Add the Task52 pilot as the third receipt for the pilot comparison. In a second invocation, replace the pilot with the complete three-original receipt. The count of versioned six-axis originals is the returned `m1_versioned` plus `distinct_new_native_local_only`.
