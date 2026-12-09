# Nonblind strain-deposit and morphology assessments, December 9

Five newly accepted originals increase the December nonblind six-axis count from 54 to **59**. One of those 59 overlaps the 488 verified pre-cutoff originals, giving **546** across either criterion. The new five are eligible on the September release and have no match among the 488 or the frozen calibration ten. The ledger adds zero formal scientific, calibration or production credit. Its 52 common-vocabulary vectors and seven native-verbatim vectors retain their own label counts.

| Original | Authored claim | Authored literature | Independent review scope |
| ---: | --- | --- | --- |
| 6,977,093 | SUPPORTED_AS_STATED | SUPPORTS | M1 independent six-axis pass. The original study names S-877 and JCM 12116 on p. 2267. JCM independently corroborates the deposit. The raw collection field cites a catalogue URL; the paper occurs twice elsewhere in the record. [Primary paper](https://doi.org/10.1099/ijs.0.02911-0) |
| 6,977,070 | supported | partially_supported | M5 accepted the retained own-case evidence, six axes, artifacts and terminal. The input-isolation/process **HOLD** remains active. |
| 5,986,435 | partially_supported | unsupported_at_abstract_depth | The original evidence and terminal pass stands. A subsequent independent finding and root triage added a material input-isolation/process **HOLD**. |
| 6,594,951 | SUPPORTED_AS_STATED | PARTIAL | The independent assessment accepts the corrected 23-isolate morphology denominator. A three-isolate subset concerned a different attribute. The source-preparation counting error remains recorded and process coverage is limited. |
| 6,943,894 | partial | unresolved | The own-case evidence and terminal pass stands. The earlier source-access incident remains on operational **HOLD**. |

The two S-877 rows make different assertions. The published type-strain deposit directly supports 6,977,093. The M5 morphology assessment for 6,977,070 graded the evidence the worker actually read. Later access to publisher bodies is recorded separately. The model check for all four M5 morphology assertions finds that the strict domain and range fail and that the house rule accepts the relation. The ledger preserves the original reviewers' relation judgments alongside those results.

## Reproduce the append

Use `scripts/adhoc/append_nonblind_assessments_20261209.py` with the three manifests in `docs/reviews/nonblind-census-manifests-20261209/`. Follow the order below with the same interpreter, original merged release, private evidence root and distinct output files. Reopen and verify each output before proceeding. The private evidence store retains the seven files for each native case, the independent source reports, the process findings and the raw scientific text. The 54-case predecessor has SHA-256 `1eba3a1acf0fd4fbdfd77d8309447448d88215e28293a931dee485e38db080ed`.

| Manifest | Expected manifest SHA-256 | Expected output SHA-256 |
| --- | --- | --- |
| `06-s877-deposit.json` | `ee71d55978364f837d7838dd0fa08e5ff743f7f3a364ca10cafe1c3ad3ac66a1` | `3c1f23db9f3e3511b55e6d183713c446cf70f715c44567cde43f9c4cf1a99243` |
| `07-native-scoped-canary.json` | `8747587b330d1d1f1638ec6b9c06f4389ad780fd0a6a26f7dc61f423b6fe0cde` | `0cbaf6f5206eb5aa43d3f38a785297ff5eb32b9932e209d2ece6981be1003ae9` |
| `08-native-scoped-remainder.json` | `15d4eeef1efd086f09e06395f45caf2485190d33cce26e7375a700113808d880` | `042c8875995cd2c2a51b01335f35ceb3d56c105d55066bf9b007e4b3a1279618` |

Provide the selected manifest's expected digest independently. For the first row use predecessor manifest SHA-256 `ac0d36d783ee40f454950604dd384a23bb703516c0df2ae7544b6f131c9ca1da`. For each subsequent row use the previous row's manifest SHA-256.

```sh
"$EDGE_PYTHON" -B scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$MANIFEST" \
  --manifest-sha256 "$MANIFEST_SHA" --previous-sha256 "$PREVIOUS_MANIFEST_SHA" --out "$OUTPUT" &&
  printf '%s  %s\n' "$EXPECTED_OUTPUT_SHA" "$OUTPUT" | shasum -a 256 -c -
```
