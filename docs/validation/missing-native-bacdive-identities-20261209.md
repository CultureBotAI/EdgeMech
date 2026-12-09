# Recover BacDive record identities for ten missing source fields

Ten of the 185 previously traced September assembly occurrences have the literal value `NA` in the native MicrobeDecoder `BacDive_ID` column. A search of all 99,392 frozen BacDive records identified one independently corroborated record for each of eight occurrences. The original field remains `NA` on all ten. Two original ordinals, 7,689,385 and 8,111,288, have no corroborated record in the screened identity fields. [Original source inventory](https://github.com/CultureBotAI/EdgeMech/pull/454) · [Versioned assembly metadata](https://github.com/CultureBotAI/EdgeMech/pull/455)

Each of the eight raw records matches the species name on the native LPSN entry, the exact GTDB strain identifier and at least two distinct collection codes from both the native CSV and its GSS type-strain row. Each has a unique plausible owner across the screened raw records. The private result preserves the original release occurrence and row digest, CSV record, both nomenclatural records, GTDB assembly and strain fields, and raw JSON pointers. It retains other candidates found through species names, designation variants and assembly accession stems.

The eight records contain 11 reference-field and three bibliography-field DOI mentions, representing seven distinct normalized keys. For seven records, the only such DOI is the LPSN database article, 10.1099/ijsem.0.004332. Ordinal 7,800,592 carries all six additional keys, including one StrainInfo dataset. Eight separate DOI mentions identify the BacDive record versions. These are record-level source leads. The lookup applies no cumulative coverage update and awards zero scientific, calibration or production credit. [Resource types](https://github.com/CultureBotAI/EdgeMech/pull/432) · [Previous source assignments](https://github.com/CultureBotAI/EdgeMech/pull/465)

## Reproduction

Use the September release census, selected scope and frozen citation catalog. Set `EVIDENCE` to the private evidence directory, `KG` to the local KG-Microbe checkout, and `CENSUS` and `EDGE_PYTHON` to the verified census and EdgeMech interpreter. Choose a new private directory for `OUT`. In Bash, run the single positive control and reopen it before running the ten-row lookup.

```bash
set -e
umask 077
mkdir -m 700 "$OUT"
args=(
  --inventory "$EVIDENCE/remaining-assembly-citation-sources-20261209/full-v2.json"
  --gtdb "$EVIDENCE/gtdb-strain-citation-corroboration-20261209/full.json"
  --rf4-proof "$EVIDENCE/geomonas-8111288-source/source-check.json"
  --microbedecoder "$KG/data/raw/database.csv"
  --raw "$KG/data/raw/bacdive_strains.json"
  --census "$CENSUS" --scope "$EVIDENCE/selected-review-scope-v1"
  --catalog "$EVIDENCE/doi-full.sqlite"
  --verifier-receipt "$EVIDENCE/doi-full-readback-v2.json"
)
export PYTHONPATH=src
tool=scripts/adhoc/lookup_missing_native_bacdive_20261209.py
"$EDGE_PYTHON" "$tool" "${args[@]}" --phase canary --ordinal 7800592 --out "$OUT/positive-canary.json"
(cd "$OUT" && shasum -a 256 -c <<'DIGEST'
f75cc2a67f4b2368057bc73d188de6dc80c2308f6945c7bcc08a6eb99644de34  positive-canary.json
DIGEST
)
"$EDGE_PYTHON" "$tool" "${args[@]}" --phase full --out "$OUT/full-after-positive.json"
(cd "$OUT" && shasum -a 256 -c <<'DIGEST'
fe5fe2056f63ee70f1923a97cdf3db59c1ba163229883dc2dff4d252fedbe577  full-after-positive.json
DIGEST
)
```

Ordinal 7,800,592 exercises all three DOI roles and the raw-reference pointer and character-span checks. For the separate negative control, use `--phase canary --ordinal 8111288` and a new output path. Its SHA-256 is `0874d89463c4fe7645eca029ea77b9d38079c3bb1c7928ebceddfadd7c90bb78`. It retained the different type strain Red69 and two similarly spelled designations. The full result reproduces both controls and preserves one row per original occurrence. A different BacDive edition or an additional documented deposit alias could resolve either open case.
