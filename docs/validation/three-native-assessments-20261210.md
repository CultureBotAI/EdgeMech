# Three independently finalized native assessments

The September release has **95 distinct eligible originals with observed authored review** through this batch. Of these, 83 have versioned six-axis assessments (77 in the common vocabulary and six retaining their authors' vocabulary). Of the 488 originals with individually attributable pre-cutoff review, one overlaps the current authored set. The union is **582 originals**. Counting only versioned assessments and the historical set gives 570. The three additions have zero overlap with either the historical set or the frozen calibration ten. They added zero scientific, calibration or production admissions. [Previous cutoff](https://github.com/CultureBotAI/EdgeMech/pull/563)

| September data ordinal | Native assessment and source scope | Independent terminal evidence |
| ---: | --- | --- |
| 295,077 | GTDB-MetaTraits Gram status for *Oenococcus oeni*. The input reports an aggregate across eight databases. The BacDive catalogue field is separate. M5 read the case inputs, including M1's account of the paper. The author rated the relation correct under the project convention and documented the strict Biolink signature failure. | Caller 59882 exited 0. A dated correction amends the time of the pre-final report edit from 02:54:22.947Z to 02:54:22.005Z. Both records are bound to the same final. |
| 7,906,458 | The September LPSN taxon-to-DOI close match records a citation as an equivalence. The independent final verifies the accountable September producer and release. A later offline source replay and M1's paper reading have separate attribution. PMID 7537074 is an auxiliary identifier. | Caller 6075 exited 0. Its entry and final digest are checked within its own section of the shared index. |
| 17,016,724 | GOLD links ACE-M to the broad Aquatic ecosystem through its native hierarchy. The author supported that habitat interpretation and judged the released relation incorrect. The independent literature evidence is limited to the attributed publisher summary and catalogue. | Caller 69253 exited 0. The original independent final left its outer exit pending. A later addendum identifies that final and records the observed exit. |

All three authors recorded partial literature support, correct endpoint categories and supported fidelity to their respective sources. The immutable assessments and their evidence, qualifications and locators remain in the private inputs.

## Reproduce the append

Use the existing `append_nonblind_assessments_20261209.py` with the same private evidence root and September release as the predecessor. Set `OUT` to a private output directory and use a fresh output filename for each invocation. From the repository root, run the first manifest, reopen its saved bytes and check its published digest before running the second.

```sh
M=docs/reviews/nonblind-census-manifests-20261209/24-verified-metatraits.json
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$M" \
  --previous-sha256 0dbc5db2694aa1a8ce9b26d9903a674c8232eaab52dd126afb193afa52b48307 \
  --manifest-sha256 8434fac29272a99c05d246d50ef684d51733ccb60b19db1cdb95ec6780fc92ae \
  --out "$OUT/canary.json"
shasum -a 256 "$OUT/canary.json"
```

The expected SHA-256 is `ade78fea0abfcf4757bf42a98934d04f4b723ac687bff4a5ccf54b1e55d2ea07` for the 197,437-byte private canary.

```sh
M=docs/reviews/nonblind-census-manifests-20261209/25-verified-lpsn-gold.json
python scripts/adhoc/append_nonblind_assessments_20261209.py \
  --root "$EVIDENCE" --release "$RELEASE" --manifest "$M" \
  --previous-sha256 8434fac29272a99c05d246d50ef684d51733ccb60b19db1cdb95ec6780fc92ae \
  --manifest-sha256 74aa1e08244603bfc62b8f3873fa4f35c6986f10d1057b0ec7878ea69880fefb \
  --out "$OUT/full.json"
shasum -a 256 "$OUT/full.json"
```

The expected full SHA-256 is `bf28ca2890cdc5a8930d21bb881fc54991f0e9232ba3a618a67c1a062287db2b` for 216,871 bytes. Every prior sparse row matches the predecessor. The canary entry matches its full counterpart.

For a future native bundle that uses these receipt formats, add its verified inventory digest, caller record, successful exit tool and completion time to `docs/reviews/nonblind-native-authorities-20261210.json`. An individual entry can give its own private evidence directory. Supply the usual append manifest with the original ordinal, occurrence ID, assessment hash, inventory hash and preceding manifest. Keep any independently issued correction alongside its original. A new receipt format needs its own tested interpretation before enrollment. The verifier checks the native input registrations, original September identity, source boundaries, six saved enums, file readbacks, independent final and terminal caller record.
